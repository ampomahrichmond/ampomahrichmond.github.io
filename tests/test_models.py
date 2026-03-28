"""Tests for core data models."""

from datetime import date, timedelta, datetime

import pytest

from options_engine.core.models import (
    Position,
    OptionsContract,
    OptionType,
    PositionStatus,
    StockSnapshot,
    PortfolioSnapshot,
)


class TestOptionsContract:
    def test_mid_price(self):
        c = OptionsContract(
            symbol="TEST",
            underlying="TST",
            option_type=OptionType.PUT,
            strike=100.0,
            expiration=date.today() + timedelta(days=7),
            bid=2.00,
            ask=2.20,
        )
        assert c.mid_price == 2.10

    def test_spread(self):
        c = OptionsContract(
            symbol="TEST",
            underlying="TST",
            option_type=OptionType.PUT,
            strike=100.0,
            expiration=date.today() + timedelta(days=7),
            bid=2.00,
            ask=2.50,
        )
        assert c.spread == 0.50
        assert round(c.spread_pct, 1) == 22.2  # 0.50 / 2.25 * 100

    def test_dte(self):
        c = OptionsContract(
            symbol="TEST",
            underlying="TST",
            option_type=OptionType.PUT,
            strike=100.0,
            expiration=date.today() + timedelta(days=5),
        )
        assert c.dte == 5


class TestPosition:
    def test_unrealized_pnl(self):
        pos = Position(
            symbol="TEST",
            underlying="TST",
            option_type=OptionType.PUT,
            strike=100.0,
            expiration=date.today() + timedelta(days=7),
            quantity=2,
            entry_price=2.00,
            current_price=2.50,
            highest_price=2.50,
            stop_price=1.50,
            cost_basis=400.0,
        )
        # (2.50 - 2.00) * 2 * 100 = 100
        assert pos.unrealized_pnl == 100.0
        assert pos.unrealized_pnl_pct == 25.0

    def test_closed_position_no_unrealized(self):
        pos = Position(
            symbol="TEST",
            underlying="TST",
            option_type=OptionType.PUT,
            strike=100.0,
            expiration=date.today(),
            quantity=1,
            entry_price=2.00,
            status=PositionStatus.CLOSED,
        )
        assert pos.unrealized_pnl == 0.0

    def test_market_value(self):
        pos = Position(
            symbol="TEST",
            underlying="TST",
            option_type=OptionType.PUT,
            strike=100.0,
            expiration=date.today() + timedelta(days=7),
            quantity=3,
            entry_price=2.00,
            current_price=2.50,
            highest_price=2.50,
            stop_price=1.50,
        )
        assert pos.market_value == 750.0  # 2.50 * 3 * 100


class TestStockSnapshot:
    def test_volume_ratio(self):
        snap = StockSnapshot(
            symbol="AAPL",
            price=180.0,
            open_price=170.0,
            high=185.0,
            low=169.0,
            close=180.0,
            volume=10_000_000,
            avg_volume=5_000_000,
            daily_change_pct=5.88,
        )
        assert snap.volume_ratio == 2.0

    def test_volume_ratio_zero_avg(self):
        snap = StockSnapshot(
            symbol="AAPL",
            price=180.0,
            open_price=170.0,
            high=185.0,
            low=169.0,
            close=180.0,
            volume=10_000_000,
            avg_volume=0,
            daily_change_pct=5.88,
        )
        assert snap.volume_ratio == 0.0
