"""Tests for the Trailing Stop Engine."""

from datetime import date, timedelta

import pytest

from options_engine.core.config import TrailingStopConfig, AdaptiveTrailingConfig, AdaptiveTrailingTier
from options_engine.core.models import Position, OptionType, PositionStatus
from options_engine.risk.trailing_stop import TrailingStopEngine


def make_position(
    entry_price: float = 2.00,
    current_price: float = 2.00,
    highest_price: float = 2.00,
    stop_price: float = 1.50,
    dte: int = 7,
) -> Position:
    """Create a test position."""
    return Position(
        symbol="AAPL240119P00150000",
        underlying="AAPL",
        option_type=OptionType.PUT,
        strike=150.0,
        expiration=date.today() + timedelta(days=dte),
        quantity=1,
        entry_price=entry_price,
        current_price=current_price,
        highest_price=highest_price,
        stop_price=stop_price,
    )


def make_config(**overrides) -> TrailingStopConfig:
    """Create a test config."""
    defaults = {
        "enabled": True,
        "initial_stop_pct": 25.0,
        "activation_profit_pct": 10.0,
        "trail_pct": 15.0,
    }
    defaults.update(overrides)
    return TrailingStopConfig(**defaults)


class TestTrailingStopEngine:
    """Tests for TrailingStopEngine."""

    def test_initial_stop_not_triggered(self):
        """Position above stop should not trigger."""
        config = make_config()
        engine = TrailingStopEngine(config)
        pos = make_position(entry_price=2.00, current_price=1.80, stop_price=1.50)

        triggered, reason = engine.update_stop(pos)
        assert not triggered

    def test_initial_stop_triggered(self):
        """Position below stop should trigger."""
        config = make_config()
        engine = TrailingStopEngine(config)
        pos = make_position(entry_price=2.00, current_price=1.40, stop_price=1.50)

        triggered, reason = engine.update_stop(pos)
        assert triggered
        assert "stop_loss" in reason

    def test_trailing_activation(self):
        """Trail should activate after reaching activation threshold."""
        config = make_config(activation_profit_pct=10.0, trail_pct=15.0)
        engine = TrailingStopEngine(config)

        # Position up 15% - above activation
        pos = make_position(
            entry_price=2.00,
            current_price=2.30,
            highest_price=2.30,
            stop_price=1.50,
        )

        triggered, _ = engine.update_stop(pos)
        assert not triggered
        # Stop should have ratcheted up from the highest price
        assert pos.stop_price > 1.50

    def test_stop_never_lowers(self):
        """Stop price should only ratchet up, never down."""
        config = make_config()
        engine = TrailingStopEngine(config)

        pos = make_position(
            entry_price=2.00,
            current_price=2.50,
            highest_price=2.50,
            stop_price=2.10,
        )

        engine.update_stop(pos)
        stop_after_high = pos.stop_price

        # Price drops but stays above stop
        pos.current_price = 2.30
        engine.update_stop(pos)

        assert pos.stop_price >= stop_after_high

    def test_adaptive_tiers(self):
        """Higher profits should result in tighter trails."""
        config = make_config()
        config.adaptive_trailing = AdaptiveTrailingConfig(
            enabled=True,
            tiers=[
                AdaptiveTrailingTier(profit_above_pct=10.0, trail_pct=15.0),
                AdaptiveTrailingTier(profit_above_pct=50.0, trail_pct=7.0),
            ],
        )
        engine = TrailingStopEngine(config)

        # 60% profit - should use 7% trail
        pos = make_position(
            entry_price=2.00,
            current_price=3.20,
            highest_price=3.20,
            stop_price=1.50,
        )

        engine.update_stop(pos)
        # With 7% trail from 3.20, stop should be ~2.976
        assert pos.stop_price > 2.90

    def test_disabled_stop(self):
        """Disabled trailing stop should never trigger."""
        config = make_config(enabled=False)
        engine = TrailingStopEngine(config)
        pos = make_position(current_price=0.10, stop_price=1.00)

        triggered, _ = engine.update_stop(pos)
        assert not triggered

    def test_closed_position_ignored(self):
        """Closed positions should be ignored."""
        config = make_config()
        engine = TrailingStopEngine(config)
        pos = make_position()
        pos.status = PositionStatus.CLOSED

        triggered, _ = engine.update_stop(pos)
        assert not triggered

    def test_highest_price_tracking(self):
        """Highest price should be tracked correctly."""
        config = make_config()
        engine = TrailingStopEngine(config)

        pos = make_position(
            entry_price=2.00,
            current_price=2.50,
            highest_price=2.00,
            stop_price=1.50,
        )

        engine.update_stop(pos)
        assert pos.highest_price == 2.50

    def test_stop_summary(self):
        """get_stop_summary should return correct data."""
        config = make_config()
        engine = TrailingStopEngine(config)
        pos = make_position(
            entry_price=2.00,
            current_price=2.40,
            highest_price=2.40,
            stop_price=1.80,
        )

        summary = engine.get_stop_summary(pos)
        assert summary["profit_pct"] == 20.0
        assert summary["is_trailing"] is True
        assert summary["entry_price"] == 2.00
        assert summary["current_price"] == 2.40
