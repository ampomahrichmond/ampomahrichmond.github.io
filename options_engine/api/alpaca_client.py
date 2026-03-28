"""Alpaca API client for market data, options, and order management."""

from __future__ import annotations

import asyncio
from datetime import datetime, date, timedelta
from typing import Optional

import structlog
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import (
    GetAssetsRequest,
    MarketOrderRequest,
    LimitOrderRequest,
    GetOrdersRequest,
)
from alpaca.trading.enums import AssetClass, AssetStatus, OrderSide, TimeInForce, QueryOrderStatus
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import (
    StockSnapshotRequest,
    StockBarsRequest,
    StockLatestQuoteRequest,
)
from alpaca.data.timeframe import TimeFrame
from tenacity import retry, stop_after_attempt, wait_exponential

from options_engine.core.config import AppConfig, Credentials
from options_engine.core.models import (
    StockSnapshot,
    OptionsContract,
    OptionType,
    PortfolioSnapshot,
)

logger = structlog.get_logger(__name__)


class AlpacaClient:
    """Unified Alpaca API client wrapping trading, data, and options endpoints."""

    def __init__(self, config: AppConfig, credentials: Credentials):
        self.config = config
        self.credentials = credentials
        self._trading_client: Optional[TradingClient] = None
        self._data_client: Optional[StockHistoricalDataClient] = None
        self._initialized = False

    def initialize(self) -> None:
        """Initialize API clients."""
        paper = self.config.is_paper()
        self._trading_client = TradingClient(
            api_key=self.credentials.alpaca_api_key,
            secret_key=self.credentials.alpaca_secret_key,
            paper=paper,
        )
        self._data_client = StockHistoricalDataClient(
            api_key=self.credentials.alpaca_api_key,
            secret_key=self.credentials.alpaca_secret_key,
        )
        self._initialized = True
        logger.info("alpaca_client_initialized", paper=paper)

    @property
    def trading(self) -> TradingClient:
        if not self._trading_client:
            raise RuntimeError("AlpacaClient not initialized. Call initialize() first.")
        return self._trading_client

    @property
    def data(self) -> StockHistoricalDataClient:
        if not self._data_client:
            raise RuntimeError("AlpacaClient not initialized. Call initialize() first.")
        return self._data_client

    # ─── Account & Portfolio ──────────────────────────────────────────────

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, max=10))
    def get_account(self) -> dict:
        """Get account information."""
        account = self.trading.get_account()
        return {
            "cash": float(account.cash),
            "equity": float(account.equity),
            "buying_power": float(account.buying_power),
            "portfolio_value": float(account.portfolio_value),
            "status": account.status,
        }

    def get_portfolio_snapshot(self) -> PortfolioSnapshot:
        """Get current portfolio state."""
        acct = self.get_account()
        positions = self.trading.get_all_positions()
        total_mv = sum(float(p.market_value) for p in positions)
        unrealized = sum(float(p.unrealized_pl) for p in positions)

        return PortfolioSnapshot(
            cash=acct["cash"],
            equity=acct["equity"],
            buying_power=acct["buying_power"],
            open_positions=len(positions),
            total_market_value=total_mv,
            unrealized_pnl=unrealized,
        )

    # ─── Market Data ─────────────────────────────────────────────────────

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, max=10))
    def get_snapshots(self, symbols: list[str]) -> dict[str, StockSnapshot]:
        """Get real-time snapshots for multiple symbols."""
        if not symbols:
            return {}

        # Process in batches of 50 to avoid API limits
        results = {}
        for i in range(0, len(symbols), 50):
            batch = symbols[i : i + 50]
            request = StockSnapshotRequest(symbol_or_symbols=batch)
            snapshots = self.data.get_stock_snapshot(request)

            for sym, snap in snapshots.items():
                try:
                    daily_bar = snap.daily_bar
                    if daily_bar is None or daily_bar.open is None or daily_bar.open == 0:
                        continue

                    change_pct = ((daily_bar.close - daily_bar.open) / daily_bar.open) * 100
                    results[sym] = StockSnapshot(
                        symbol=sym,
                        price=float(daily_bar.close),
                        open_price=float(daily_bar.open),
                        high=float(daily_bar.high),
                        low=float(daily_bar.low),
                        close=float(daily_bar.close),
                        volume=int(daily_bar.volume),
                        daily_change_pct=round(change_pct, 2),
                    )
                except Exception as e:
                    logger.warning("snapshot_parse_error", symbol=sym, error=str(e))
                    continue

        return results

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, max=10))
    def get_bars(
        self, symbol: str, timeframe: TimeFrame = TimeFrame.Day, limit: int = 20
    ) -> list[dict]:
        """Get historical bars for a symbol."""
        end = datetime.now()
        start = end - timedelta(days=limit * 2)  # Account for weekends/holidays

        request = StockBarsRequest(
            symbol_or_symbols=symbol,
            timeframe=timeframe,
            start=start,
            limit=limit,
        )
        bars = self.data.get_stock_bars(request)
        result = []
        for bar in bars[symbol]:
            result.append({
                "timestamp": bar.timestamp,
                "open": float(bar.open),
                "high": float(bar.high),
                "low": float(bar.low),
                "close": float(bar.close),
                "volume": int(bar.volume),
            })
        return result

    # ─── Asset Discovery ─────────────────────────────────────────────────

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, max=10))
    def get_tradeable_assets(self) -> list[str]:
        """Get all tradeable US equity symbols."""
        request = GetAssetsRequest(
            asset_class=AssetClass.US_EQUITY,
            status=AssetStatus.ACTIVE,
        )
        assets = self.trading.get_all_assets(request)
        return [
            a.symbol
            for a in assets
            if a.tradable and a.shortable and a.easy_to_borrow
        ]

    # ─── Options Chain ───────────────────────────────────────────────────

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, max=10))
    def get_options_chain(
        self,
        underlying: str,
        expiration_date: Optional[date] = None,
        expiration_date_gte: Optional[date] = None,
        expiration_date_lte: Optional[date] = None,
        option_type: Optional[str] = None,
        strike_price_gte: Optional[float] = None,
        strike_price_lte: Optional[float] = None,
    ) -> list[OptionsContract]:
        """
        Fetch options chain for an underlying symbol.

        Uses Alpaca's options API to get available contracts.
        """
        params: dict = {
            "underlying_symbols": underlying,
            "status": "active",
            "limit": 100,
        }

        if expiration_date:
            params["expiration_date"] = expiration_date.isoformat()
        if expiration_date_gte:
            params["expiration_date_gte"] = expiration_date_gte.isoformat()
        if expiration_date_lte:
            params["expiration_date_lte"] = expiration_date_lte.isoformat()
        if option_type:
            params["type"] = option_type
        if strike_price_gte is not None:
            params["strike_price_gte"] = str(strike_price_gte)
        if strike_price_lte is not None:
            params["strike_price_lte"] = str(strike_price_lte)

        try:
            # Use the trading client's REST interface for options
            response = self.trading._get(  # noqa: SLF001
                f"/v2/options/contracts", params
            )

            contracts = []
            option_contracts = response if isinstance(response, list) else response.get("option_contracts", [])
            for item in option_contracts:
                try:
                    exp = item.get("expiration_date", "")
                    if isinstance(exp, str):
                        exp = date.fromisoformat(exp)

                    contracts.append(OptionsContract(
                        symbol=item.get("symbol", ""),
                        underlying=underlying,
                        option_type=OptionType.PUT if item.get("type") == "put" else OptionType.CALL,
                        strike=float(item.get("strike_price", 0)),
                        expiration=exp,
                        open_interest=int(item.get("open_interest", 0)),
                    ))
                except Exception as e:
                    logger.debug("contract_parse_skip", error=str(e))
                    continue

            return contracts

        except Exception as e:
            logger.error("options_chain_error", underlying=underlying, error=str(e))
            return []

    def get_option_quote(self, contract_symbol: str) -> Optional[dict]:
        """Get real-time quote for an options contract."""
        try:
            response = self.trading._get(  # noqa: SLF001
                f"/v2/options/contracts/{contract_symbol}"
            )
            return response
        except Exception as e:
            logger.error("option_quote_error", symbol=contract_symbol, error=str(e))
            return None

    def has_options(self, symbol: str) -> bool:
        """Check if a symbol has tradeable options."""
        today = date.today()
        contracts = self.get_options_chain(
            underlying=symbol,
            expiration_date_gte=today,
            expiration_date_lte=today + timedelta(days=30),
            option_type="put",
        )
        return len(contracts) > 0

    # ─── Order Management ────────────────────────────────────────────────

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, max=10))
    def submit_option_order(
        self,
        contract_symbol: str,
        qty: int,
        side: str = "buy",
        order_type: str = "limit",
        limit_price: Optional[float] = None,
        time_in_force: str = "day",
    ) -> dict:
        """Submit an options order."""
        order_data = {
            "symbol": contract_symbol,
            "qty": str(qty),
            "side": side,
            "type": order_type,
            "time_in_force": time_in_force,
        }
        if limit_price is not None:
            order_data["limit_price"] = str(round(limit_price, 2))

        try:
            response = self.trading._post(  # noqa: SLF001
                "/v2/orders", order_data
            )
            logger.info(
                "option_order_submitted",
                symbol=contract_symbol,
                side=side,
                qty=qty,
                limit_price=limit_price,
            )
            return response
        except Exception as e:
            logger.error("order_submission_error", symbol=contract_symbol, error=str(e))
            raise

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, max=10))
    def close_option_position(self, contract_symbol: str, qty: int) -> dict:
        """Close an options position by selling to close."""
        return self.submit_option_order(
            contract_symbol=contract_symbol,
            qty=qty,
            side="sell",
            order_type="market",
            time_in_force="day",
        )

    def get_order(self, order_id: str) -> dict:
        """Get order status by ID."""
        order = self.trading.get_order_by_id(order_id)
        return {
            "id": str(order.id),
            "status": order.status,
            "filled_qty": order.filled_qty,
            "filled_avg_price": float(order.filled_avg_price) if order.filled_avg_price else 0,
            "symbol": order.symbol,
        }

    def get_open_orders(self) -> list[dict]:
        """Get all open orders."""
        request = GetOrdersRequest(status=QueryOrderStatus.OPEN)
        orders = self.trading.get_orders(request)
        return [
            {
                "id": str(o.id),
                "symbol": o.symbol,
                "side": o.side,
                "qty": o.qty,
                "status": o.status,
                "type": o.type,
            }
            for o in orders
        ]

    def cancel_order(self, order_id: str) -> None:
        """Cancel an open order."""
        self.trading.cancel_order_by_id(order_id)
        logger.info("order_cancelled", order_id=order_id)

    def cancel_all_orders(self) -> None:
        """Cancel all open orders."""
        self.trading.cancel_orders()
        logger.info("all_orders_cancelled")

    # ─── Market Status ───────────────────────────────────────────────────

    def is_market_open(self) -> bool:
        """Check if the market is currently open."""
        clock = self.trading.get_clock()
        return clock.is_open

    def get_market_clock(self) -> dict:
        """Get market clock information."""
        clock = self.trading.get_clock()
        return {
            "is_open": clock.is_open,
            "next_open": clock.next_open,
            "next_close": clock.next_close,
            "timestamp": clock.timestamp,
        }

    def get_next_market_close(self) -> datetime:
        """Get the next market close time."""
        clock = self.trading.get_clock()
        return clock.next_close
