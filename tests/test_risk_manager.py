"""Tests for the Risk Manager."""

from datetime import date, timedelta

import pytest

from options_engine.core.config import AppConfig
from options_engine.core.models import Position, PortfolioSnapshot, OptionType, PositionStatus
from options_engine.risk.risk_manager import RiskManager


def make_portfolio(equity: float = 100000.0, **kwargs) -> PortfolioSnapshot:
    defaults = {
        "cash": equity * 0.5,
        "equity": equity,
        "buying_power": equity * 0.8,
        "open_positions": 0,
    }
    defaults.update(kwargs)
    return PortfolioSnapshot(**defaults)


def make_position(underlying: str = "AAPL", dte: int = 5) -> Position:
    return Position(
        symbol=f"{underlying}240119P00150000",
        underlying=underlying,
        option_type=OptionType.PUT,
        strike=150.0,
        expiration=date.today() + timedelta(days=dte),
        quantity=1,
        entry_price=2.00,
        current_price=2.00,
        highest_price=2.00,
        stop_price=1.50,
    )


class TestRiskManager:
    def setup_method(self):
        self.config = AppConfig()
        self.config.risk.max_open_positions = 5
        self.config.risk.max_daily_loss_pct = 5.0
        self.config.risk.max_drawdown_pct = 15.0
        self.rm = RiskManager(self.config)
        self.rm.initialize(make_portfolio(100000.0))

    def test_allows_trade_normal_conditions(self):
        """Should allow trade under normal conditions."""
        portfolio = make_portfolio(100000.0)
        allowed, reason = self.rm.check_pre_trade(portfolio, [], 0)
        assert allowed
        assert reason == "ok"

    def test_blocks_max_positions(self):
        """Should block when max positions reached."""
        portfolio = make_portfolio()
        positions = [make_position(f"SYM{i}") for i in range(5)]

        allowed, reason = self.rm.check_pre_trade(portfolio, positions, 0)
        assert not allowed
        assert "max_positions" in reason

    def test_blocks_daily_loss_limit(self):
        """Should halt when daily loss limit is hit."""
        # Equity dropped 6% from start
        portfolio = make_portfolio(94000.0)

        allowed, reason = self.rm.check_pre_trade(portfolio, [], 0)
        assert not allowed
        assert "daily_loss" in reason
        assert self.rm.is_halted

    def test_blocks_drawdown(self):
        """Should halt when max drawdown is hit."""
        # Peak was 100k, now 84k = 16% drawdown
        portfolio = make_portfolio(84000.0)

        allowed, reason = self.rm.check_pre_trade(portfolio, [], 0)
        assert not allowed
        assert "drawdown" in reason

    def test_circuit_breaker(self):
        """Should trigger circuit breaker after consecutive losses."""
        self.config.risk.circuit_breaker.consecutive_losses = 3
        portfolio = make_portfolio()

        allowed, reason = self.rm.check_pre_trade(portfolio, [], 3)
        assert not allowed
        assert "circuit_breaker" in reason
        assert self.rm.is_circuit_breaker_active

    def test_new_day_resets(self):
        """New trading day should reset daily limits."""
        # Trigger daily halt
        portfolio = make_portfolio(94000.0)
        self.rm.check_pre_trade(portfolio, [], 0)
        assert self.rm.is_halted

        # New day
        self.rm.new_trading_day(make_portfolio(94000.0))
        assert not self.rm.is_halted

    def test_expiry_day_close(self):
        """Should flag positions for close on expiry day."""
        pos = make_position(dte=0)  # Expires today
        to_close = self.rm.check_expiry_close([pos], minutes_to_close=20)
        assert len(to_close) == 1

    def test_expiry_day_not_close_early(self):
        """Should not close if plenty of time left."""
        self.config.risk.auto_close_minutes_before_close = 30
        pos = make_position(dte=0)
        to_close = self.rm.check_expiry_close([pos], minutes_to_close=60)
        assert len(to_close) == 0

    def test_risk_summary(self):
        """Risk summary should contain all key fields."""
        portfolio = make_portfolio()
        summary = self.rm.get_risk_summary(portfolio)

        assert "halted" in summary
        assert "daily_pnl_pct" in summary
        assert "drawdown_pct" in summary
        assert "circuit_breaker_active" in summary
