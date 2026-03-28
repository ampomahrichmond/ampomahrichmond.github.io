"""Position Manager - Tracks and manages all open options positions."""

from __future__ import annotations

from datetime import datetime, date
from typing import Optional

import structlog

from options_engine.api.alpaca_client import AlpacaClient
from options_engine.core.config import AppConfig
from options_engine.core.models import (
    Position,
    PositionStatus,
    OptionsContract,
    TradeSignal,
    TradeRecord,
    OptionType,
)

logger = structlog.get_logger(__name__)


class PositionManager:
    """
    Manages the lifecycle of options positions.

    Responsibilities:
    - Opening new positions with proper sizing
    - Tracking open positions
    - Closing positions (stop loss, take profit, expiry)
    - Trade journaling
    """

    def __init__(self, config: AppConfig, client: AlpacaClient):
        self.config = config
        self.client = client
        self._positions: dict[str, Position] = {}  # id -> Position
        self._trade_history: list[TradeRecord] = []
        self._daily_pnl: float = 0.0
        self._consecutive_losses: int = 0

    # ─── Position Opening ────────────────────────────────────────────────

    def open_position(
        self,
        signal: TradeSignal,
        contract: OptionsContract,
        quantity: int,
    ) -> Optional[Position]:
        """
        Open a new options position.

        Steps:
        1. Validate position limits
        2. Submit order via Alpaca
        3. Create and track position
        """
        # Validate limits
        if not self._validate_new_position(signal, contract):
            return None

        # Calculate limit price (use mid price with small buffer)
        limit_price = contract.mid_price
        if limit_price <= 0:
            limit_price = contract.ask  # Fallback to ask

        if limit_price <= 0:
            logger.warning("no_valid_price", contract=contract.symbol)
            return None

        # Submit order
        try:
            order_response = self.client.submit_option_order(
                contract_symbol=contract.symbol,
                qty=quantity,
                side="buy",
                order_type="limit",
                limit_price=round(limit_price, 2),
                time_in_force="day",
            )

            order_id = order_response.get("id", "")
        except Exception as e:
            logger.error("order_failed", contract=contract.symbol, error=str(e))
            return None

        # Create position record
        cost_basis = limit_price * quantity * 100  # Options are 100 shares per contract

        # Calculate initial stop
        stop_config = self.config.trailing_stop
        initial_stop = limit_price * (1 - stop_config.initial_stop_pct / 100)

        position = Position(
            symbol=contract.symbol,
            underlying=contract.underlying,
            option_type=contract.option_type,
            strike=contract.strike,
            expiration=contract.expiration,
            quantity=quantity,
            entry_price=limit_price,
            current_price=limit_price,
            highest_price=limit_price,
            stop_price=max(initial_stop, 0.01),
            trail_pct=stop_config.trail_pct,
            signal_id=signal.id,
            order_id=order_id,
            cost_basis=cost_basis,
        )

        self._positions[position.id] = position

        logger.info(
            "position_opened",
            id=position.id,
            symbol=contract.symbol,
            underlying=contract.underlying,
            strike=contract.strike,
            expiration=contract.expiration.isoformat(),
            qty=quantity,
            entry_price=limit_price,
            cost_basis=cost_basis,
            stop_price=position.stop_price,
        )

        return position

    def _validate_new_position(
        self, signal: TradeSignal, contract: OptionsContract
    ) -> bool:
        """Validate that opening a new position is allowed."""
        risk_cfg = self.config.risk
        open_positions = self.get_open_positions()

        # Max positions
        if len(open_positions) >= risk_cfg.max_open_positions:
            logger.warning("max_positions_reached", max=risk_cfg.max_open_positions)
            return False

        # Max per sector
        sector = signal.stock_snapshot.sector
        if sector:
            sector_count = sum(
                1 for p in open_positions if p.underlying == signal.symbol
            )
            if sector_count >= risk_cfg.max_positions_per_sector:
                logger.warning(
                    "max_sector_positions",
                    sector=sector,
                    max=risk_cfg.max_positions_per_sector,
                )
                return False

        # Don't double up on the same underlying
        for p in open_positions:
            if p.underlying == contract.underlying:
                logger.warning("duplicate_underlying", symbol=contract.underlying)
                return False

        return True

    # ─── Position Sizing ─────────────────────────────────────────────────

    def calculate_position_size(
        self, contract: OptionsContract, portfolio_value: float
    ) -> int:
        """
        Calculate the number of contracts to buy.

        Methods:
        - fixed_risk: Risk a fixed % of portfolio per trade
        - fixed_amount: Use a fixed dollar amount per trade
        - kelly: Kelly criterion-based sizing
        """
        sizing = self.config.strategy.position_sizing
        price = contract.mid_price

        if price <= 0:
            return 0

        cost_per_contract = price * 100  # 100 shares per contract

        if sizing.method == "fixed_risk":
            max_risk_dollars = portfolio_value * (sizing.max_risk_per_trade_pct / 100)
            qty = int(max_risk_dollars / cost_per_contract)

        elif sizing.method == "fixed_amount":
            qty = int(sizing.fixed_amount_per_trade / cost_per_contract)

        elif sizing.method == "kelly":
            # Simplified Kelly: use fraction of what fixed_risk would suggest
            max_risk_dollars = portfolio_value * (sizing.max_risk_per_trade_pct / 100)
            qty = int((max_risk_dollars * sizing.kelly_fraction) / cost_per_contract)

        else:
            qty = 1

        # Ensure at least 1 contract but respect max allocation
        qty = max(1, qty)

        # Check total allocation limit
        current_allocation = sum(p.cost_basis for p in self.get_open_positions())
        max_allocation = portfolio_value * (sizing.max_portfolio_allocation_pct / 100)
        remaining = max_allocation - current_allocation

        if cost_per_contract * qty > remaining:
            qty = int(remaining / cost_per_contract)

        return max(0, qty)

    # ─── Position Tracking ───────────────────────────────────────────────

    def get_open_positions(self) -> list[Position]:
        """Get all currently open positions."""
        return [p for p in self._positions.values() if p.status == PositionStatus.OPEN]

    def get_position(self, position_id: str) -> Optional[Position]:
        """Get a specific position by ID."""
        return self._positions.get(position_id)

    def get_position_by_symbol(self, symbol: str) -> Optional[Position]:
        """Get an open position by contract symbol."""
        for p in self._positions.values():
            if p.symbol == symbol and p.status == PositionStatus.OPEN:
                return p
        return None

    def update_position_price(self, position_id: str, current_price: float) -> None:
        """Update the current price of a position."""
        pos = self._positions.get(position_id)
        if not pos or pos.status != PositionStatus.OPEN:
            return

        pos.current_price = current_price
        if current_price > pos.highest_price:
            pos.highest_price = current_price

    # ─── Position Closing ────────────────────────────────────────────────

    def close_position(
        self, position_id: str, exit_price: float, exit_reason: str
    ) -> Optional[TradeRecord]:
        """
        Close a position and record the trade.
        """
        pos = self._positions.get(position_id)
        if not pos or pos.status != PositionStatus.OPEN:
            logger.warning("close_invalid_position", id=position_id)
            return None

        # Submit sell order
        try:
            self.client.close_option_position(pos.symbol, pos.quantity)
        except Exception as e:
            logger.error(
                "close_order_failed",
                id=position_id,
                symbol=pos.symbol,
                error=str(e),
            )
            return None

        # Update position
        now = datetime.utcnow()
        pos.status = PositionStatus.CLOSED
        pos.exit_time = now
        pos.exit_price = exit_price
        pos.exit_reason = exit_reason
        pos.realized_pnl = (exit_price - pos.entry_price) * pos.quantity * 100

        # Track PnL
        self._daily_pnl += pos.realized_pnl
        if pos.realized_pnl < 0:
            self._consecutive_losses += 1
        else:
            self._consecutive_losses = 0

        # Create trade record
        hold_duration = (now - pos.entry_time).total_seconds() / 3600
        pnl_pct = ((exit_price - pos.entry_price) / pos.entry_price) * 100

        record = TradeRecord(
            symbol=pos.symbol,
            underlying=pos.underlying,
            option_type=pos.option_type,
            strike=pos.strike,
            expiration=pos.expiration,
            quantity=pos.quantity,
            entry_price=pos.entry_price,
            exit_price=exit_price,
            entry_time=pos.entry_time,
            exit_time=now,
            exit_reason=exit_reason,
            pnl=pos.realized_pnl,
            pnl_pct=round(pnl_pct, 2),
            hold_duration_hours=round(hold_duration, 2),
        )

        self._trade_history.append(record)

        logger.info(
            "position_closed",
            id=position_id,
            symbol=pos.symbol,
            exit_reason=exit_reason,
            pnl=round(pos.realized_pnl, 2),
            pnl_pct=round(pnl_pct, 2),
            hold_hours=round(hold_duration, 2),
        )

        return record

    def close_all_positions(self, reason: str = "manual_close") -> list[TradeRecord]:
        """Close all open positions."""
        records = []
        for pos in self.get_open_positions():
            record = self.close_position(pos.id, pos.current_price, reason)
            if record:
                records.append(record)
        return records

    # ─── Analytics ───────────────────────────────────────────────────────

    @property
    def trade_history(self) -> list[TradeRecord]:
        return self._trade_history

    @property
    def daily_pnl(self) -> float:
        return self._daily_pnl

    @property
    def consecutive_losses(self) -> int:
        return self._consecutive_losses

    def reset_daily_stats(self) -> None:
        """Reset daily tracking (call at start of each trading day)."""
        self._daily_pnl = 0.0

    def get_stats(self) -> dict:
        """Get trading statistics."""
        history = self._trade_history
        if not history:
            return {
                "total_trades": 0,
                "win_rate": 0,
                "avg_pnl": 0,
                "total_pnl": 0,
            }

        wins = [t for t in history if t.pnl > 0]
        losses = [t for t in history if t.pnl <= 0]
        total_pnl = sum(t.pnl for t in history)
        avg_pnl = total_pnl / len(history)
        avg_win = sum(t.pnl for t in wins) / len(wins) if wins else 0
        avg_loss = sum(t.pnl for t in losses) / len(losses) if losses else 0

        return {
            "total_trades": len(history),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": round(len(wins) / len(history) * 100, 1),
            "total_pnl": round(total_pnl, 2),
            "avg_pnl": round(avg_pnl, 2),
            "avg_win": round(avg_win, 2),
            "avg_loss": round(avg_loss, 2),
            "profit_factor": round(
                abs(sum(t.pnl for t in wins) / sum(t.pnl for t in losses)), 2
            )
            if losses and sum(t.pnl for t in losses) != 0
            else float("inf"),
            "daily_pnl": round(self._daily_pnl, 2),
            "consecutive_losses": self._consecutive_losses,
        }
