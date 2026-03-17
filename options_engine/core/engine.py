"""Main Trading Engine - Orchestrates all components."""

from __future__ import annotations

import asyncio
import signal
import time
from datetime import datetime, date
from typing import Optional

import structlog

from options_engine.api.alpaca_client import AlpacaClient
from options_engine.core.config import AppConfig, Credentials
from options_engine.core.models import PositionStatus, TradeSignal
from options_engine.core.scanner import MarketScanner
from options_engine.core.options_analyzer import OptionsAnalyzer
from options_engine.core.position_manager import PositionManager
from options_engine.monitoring.dashboard import TradingDashboard
from options_engine.monitoring.webhooks import WebhookNotifier
from options_engine.risk.risk_manager import RiskManager
from options_engine.risk.trailing_stop import TrailingStopEngine
from options_engine.strategies.strategy_registry import StrategyRegistry

logger = structlog.get_logger(__name__)


class TradingEngine:
    """
    Main orchestrator for the Options Trading Engine.

    Lifecycle:
    1. Initialize all components
    2. Main loop:
       a. Scan for top gainers
       b. Generate trading signals
       c. Pre-trade risk checks
       d. Find optimal contracts
       e. Open positions
       f. Monitor positions (trailing stops)
       g. Close positions (stop loss / take profit / expiry)
    3. Shutdown gracefully
    """

    def __init__(self, config: AppConfig, credentials: Credentials):
        self.config = config
        self.credentials = credentials

        # Core components
        self.client = AlpacaClient(config, credentials)
        self.scanner = MarketScanner(config, self.client)
        self.analyzer = OptionsAnalyzer(config, self.client)
        self.position_manager = PositionManager(config, self.client)
        self.risk_manager = RiskManager(config)
        self.trailing_stop = TrailingStopEngine(config.trailing_stop)
        self.dashboard = TradingDashboard()
        self.notifier = WebhookNotifier(
            config.monitoring.webhooks, credentials.webhook_url
        )

        # Strategy
        strategy_name = config.strategy.name
        self.strategy = StrategyRegistry.get(strategy_name, config)

        # State
        self._running = False
        self._paused = False
        self._shutdown_event = asyncio.Event()
        self._last_scan_time: Optional[datetime] = None
        self._last_trading_day: Optional[date] = None
        self._cycle_count = 0

    async def start(self) -> None:
        """Initialize and start the trading engine."""
        logger.info("engine_starting", mode=self.config.engine.mode)

        # Initialize API client
        self.client.initialize()

        # Verify connectivity
        account = self.client.get_account()
        logger.info(
            "account_connected",
            equity=account["equity"],
            buying_power=account["buying_power"],
            status=account["status"],
        )

        # Initialize risk manager
        portfolio = self.client.get_portfolio_snapshot()
        self.risk_manager.initialize(portfolio)

        # Register signal handlers
        self._register_signals()

        self._running = True
        logger.info("engine_started", strategy=self.config.strategy.name)

        # Start main loop
        await self._main_loop()

    async def _main_loop(self) -> None:
        """Main trading loop."""
        scan_interval = self.config.scanner.scan_interval_minutes * 60
        monitor_interval = self.config.engine.heartbeat_interval_sec

        while self._running:
            try:
                # Check if market is open
                if not self.client.is_market_open():
                    self.dashboard.update(engine_status="MARKET_CLOSED")
                    logger.info("market_closed_waiting")
                    await asyncio.sleep(60)
                    continue

                # New day check
                self._check_new_day()

                if self._paused:
                    self.dashboard.update(engine_status="PAUSED")
                    await asyncio.sleep(5)
                    continue

                self.dashboard.update(engine_status="RUNNING")
                self._cycle_count += 1

                # Phase 1: Scan (on interval)
                now = datetime.utcnow()
                should_scan = (
                    self._last_scan_time is None
                    or (now - self._last_scan_time).total_seconds() >= scan_interval
                )

                if should_scan:
                    await self._scan_and_trade_cycle()
                    self._last_scan_time = now

                # Phase 2: Monitor positions (every heartbeat)
                await self._monitor_positions()

                # Phase 3: Check expiry closes
                await self._check_expiry_closes()

                # Phase 4: Update dashboard
                await self._update_dashboard()

                # Wait for next heartbeat
                await asyncio.sleep(monitor_interval)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("main_loop_error", error=str(e), exc_info=True)
                await self.notifier.notify("error", {"error": str(e)})
                await asyncio.sleep(30)

        await self._shutdown()

    async def _scan_and_trade_cycle(self) -> None:
        """Full scan -> signal -> trade cycle."""
        logger.info("scan_cycle_started", cycle=self._cycle_count)

        # Step 1: Scan for top gainers
        candidates = await self.scanner.scan()
        if not candidates:
            logger.info("no_candidates_found")
            return

        # Update dashboard with scanner results
        scanner_display = [
            {
                "symbol": s.symbol,
                "change": s.daily_change_pct,
                "price": s.price,
            }
            for s in candidates
        ]
        self.dashboard.update(scanner_results=scanner_display)

        # Step 2: Get historical data for RSI calculation
        historical_data = {}
        for snap in candidates[:15]:  # Limit API calls
            try:
                bars = self.client.get_bars(snap.symbol, limit=20)
                if bars:
                    historical_data[snap.symbol] = bars
            except Exception as e:
                logger.debug("bars_fetch_error", symbol=snap.symbol, error=str(e))

        # Step 3: Generate signals
        signals = self.strategy.generate_signals(candidates, historical_data)
        if not signals:
            logger.info("no_signals_generated")
            return

        # Step 4: Process signals (open positions)
        for signal in signals:
            await self._process_signal(signal)

    async def _process_signal(self, signal: TradeSignal) -> None:
        """Process a single trading signal."""
        # Pre-trade risk check
        portfolio = self.client.get_portfolio_snapshot()
        open_positions = self.position_manager.get_open_positions()

        allowed, reason = self.risk_manager.check_pre_trade(
            portfolio, open_positions, self.position_manager.consecutive_losses
        )
        if not allowed:
            logger.info("trade_blocked_by_risk", symbol=signal.symbol, reason=reason)
            return

        # Find optimal contract
        contract = self.analyzer.find_optimal_contract(signal.stock_snapshot)
        if not contract:
            logger.info("no_suitable_contract", symbol=signal.symbol)
            return

        # Calculate position size
        qty = self.position_manager.calculate_position_size(
            contract, portfolio.equity
        )
        if qty <= 0:
            logger.info("position_size_zero", symbol=signal.symbol)
            return

        # Open position
        position = self.position_manager.open_position(signal, contract, qty)
        if position:
            await self.notifier.notify("trade_opened", {
                "symbol": position.underlying,
                "contract": position.symbol,
                "strike": position.strike,
                "expiration": position.expiration.isoformat(),
                "quantity": position.quantity,
                "entry_price": position.entry_price,
                "signal_strength": signal.strength.value,
                "reason": signal.entry_reason,
            })

    async def _monitor_positions(self) -> None:
        """Monitor all open positions and update trailing stops."""
        positions = self.position_manager.get_open_positions()
        if not positions:
            return

        for pos in positions:
            # Get current option price
            try:
                quote = self.client.get_option_quote(pos.symbol)
                if quote:
                    bid = float(quote.get("bid", 0) or 0)
                    ask = float(quote.get("ask", 0) or 0)
                    current = (bid + ask) / 2 if bid > 0 and ask > 0 else pos.current_price
                    self.position_manager.update_position_price(pos.id, current)
            except Exception as e:
                logger.debug("quote_error", symbol=pos.symbol, error=str(e))
                continue

            # Update trailing stop
            should_close, reason = self.trailing_stop.update_stop(pos)
            if should_close:
                record = self.position_manager.close_position(
                    pos.id, pos.current_price, reason
                )
                if record:
                    await self.notifier.notify("stop_triggered", {
                        "symbol": pos.underlying,
                        "exit_reason": reason,
                        "pnl": record.pnl,
                        "pnl_pct": record.pnl_pct,
                        "hold_hours": record.hold_duration_hours,
                    })

            # Check for risk-based close
            should_close_risk, risk_reason = self.risk_manager.should_close_position(pos)
            if should_close_risk:
                record = self.position_manager.close_position(
                    pos.id, pos.current_price, risk_reason
                )
                if record:
                    await self.notifier.notify("trade_closed", {
                        "symbol": pos.underlying,
                        "exit_reason": risk_reason,
                        "pnl": record.pnl,
                    })

    async def _check_expiry_closes(self) -> None:
        """Close positions that are expiring today."""
        positions = self.position_manager.get_open_positions()
        if not positions:
            return

        try:
            close_time = self.client.get_next_market_close()
            now = datetime.utcnow()
            minutes_to_close = max(0, int((close_time - now).total_seconds() / 60))

            to_close = self.risk_manager.check_expiry_close(positions, minutes_to_close)
            for pos in to_close:
                record = self.position_manager.close_position(
                    pos.id, pos.current_price, "expiry_day_auto_close"
                )
                if record:
                    await self.notifier.notify("trade_closed", {
                        "symbol": pos.underlying,
                        "exit_reason": "expiry_day_auto_close",
                        "pnl": record.pnl,
                    })
        except Exception as e:
            logger.debug("expiry_check_error", error=str(e))

    async def _update_dashboard(self) -> None:
        """Update the live dashboard with current state."""
        try:
            portfolio = self.client.get_portfolio_snapshot()
            positions = self.position_manager.get_open_positions()
            risk_summary = self.risk_manager.get_risk_summary(portfolio)
            trade_stats = self.position_manager.get_stats()

            stop_summaries = [
                self.trailing_stop.get_stop_summary(pos) for pos in positions
            ]

            self.dashboard.update(
                portfolio=portfolio,
                positions=positions,
                risk_summary=risk_summary,
                trade_stats=trade_stats,
                stop_summaries=stop_summaries,
            )
        except Exception as e:
            logger.debug("dashboard_update_error", error=str(e))

    def _check_new_day(self) -> None:
        """Check for new trading day and reset daily trackers."""
        today = date.today()
        if self._last_trading_day != today:
            portfolio = self.client.get_portfolio_snapshot()
            self.risk_manager.new_trading_day(portfolio)
            self.position_manager.reset_daily_stats()

            # Check for new week (Monday)
            if today.weekday() == 0:
                self.risk_manager.new_trading_week(portfolio)

            self._last_trading_day = today
            self._last_scan_time = None  # Force immediate scan

    def _register_signals(self) -> None:
        """Register OS signal handlers for graceful shutdown."""
        for sig in (signal.SIGINT, signal.SIGTERM):
            asyncio.get_event_loop().add_signal_handler(
                sig, lambda: asyncio.create_task(self.stop())
            )

    async def stop(self) -> None:
        """Signal the engine to stop."""
        logger.info("engine_stop_requested")
        self._running = False
        self._shutdown_event.set()

    async def _shutdown(self) -> None:
        """Graceful shutdown procedure."""
        logger.info("engine_shutting_down")
        self.dashboard.update(engine_status="SHUTTING_DOWN")

        # Close all positions if configured
        open_positions = self.position_manager.get_open_positions()
        if open_positions:
            logger.info("closing_positions_on_shutdown", count=len(open_positions))
            records = self.position_manager.close_all_positions("engine_shutdown")
            for record in records:
                await self.notifier.notify("trade_closed", {
                    "symbol": record.underlying,
                    "exit_reason": "engine_shutdown",
                    "pnl": record.pnl,
                })

        # Print final summary
        portfolio = self.client.get_portfolio_snapshot()
        trade_stats = self.position_manager.get_stats()
        self.dashboard.print_summary(portfolio, None, trade_stats)

        logger.info("engine_stopped", total_trades=trade_stats.get("total_trades", 0))

    def pause(self) -> None:
        """Pause trading (monitoring continues)."""
        self._paused = True
        logger.info("engine_paused")

    def resume(self) -> None:
        """Resume trading."""
        self._paused = False
        logger.info("engine_resumed")

    def force_scan(self) -> None:
        """Force an immediate scan on next cycle."""
        self._last_scan_time = None
        logger.info("force_scan_requested")
