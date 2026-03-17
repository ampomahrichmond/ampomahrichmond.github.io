"""Tests for the Mean Reversion PUT Strategy."""

from datetime import datetime

import pytest

from options_engine.core.config import AppConfig
from options_engine.core.models import StockSnapshot, SignalStrength, OptionType
from options_engine.strategies.mean_reversion_put import MeanReversionPutStrategy


def make_snapshot(
    symbol: str = "TSLA",
    price: float = 250.0,
    daily_change_pct: float = 15.0,
    volume: int = 5_000_000,
    avg_volume: int = 2_000_000,
    high: float = 260.0,
) -> StockSnapshot:
    return StockSnapshot(
        symbol=symbol,
        price=price,
        open_price=price / (1 + daily_change_pct / 100),
        high=high,
        low=price * 0.95,
        close=price,
        volume=volume,
        avg_volume=avg_volume,
        daily_change_pct=daily_change_pct,
    )


class TestMeanReversionPutStrategy:
    def setup_method(self):
        self.config = AppConfig()
        # Disable time checks for testing
        self.config.strategy.entry.no_entry_before = "00:00"
        self.config.strategy.entry.no_entry_after = "23:59"
        self.strategy = MeanReversionPutStrategy(self.config)

    def test_strong_signal_high_change(self):
        """20%+ change with volume surge should be STRONG."""
        candidates = [make_snapshot(daily_change_pct=25.0, volume=10_000_000)]
        signals = self.strategy.generate_signals(candidates)

        assert len(signals) == 1
        assert signals[0].strength == SignalStrength.STRONG
        assert signals[0].signal_type == OptionType.PUT

    def test_moderate_signal(self):
        """10% change should be at least MODERATE."""
        candidates = [make_snapshot(daily_change_pct=10.0)]
        signals = self.strategy.generate_signals(candidates)

        assert len(signals) == 1
        assert signals[0].strength in (SignalStrength.MODERATE, SignalStrength.STRONG)

    def test_weak_signal_low_change(self):
        """5% change should generate WEAK signal."""
        candidates = [make_snapshot(daily_change_pct=5.0, volume=2_000_000, avg_volume=2_000_000)]
        signals = self.strategy.generate_signals(candidates)

        assert len(signals) == 1
        assert signals[0].strength == SignalStrength.WEAK

    def test_below_threshold_no_signal(self):
        """Below 5% change should not generate a signal."""
        candidates = [make_snapshot(daily_change_pct=3.0)]
        signals = self.strategy.generate_signals(candidates)

        assert len(signals) == 0

    def test_multiple_candidates_sorted(self):
        """Multiple candidates should be sorted by strength then change %."""
        candidates = [
            make_snapshot(symbol="A", daily_change_pct=8.0),
            make_snapshot(symbol="B", daily_change_pct=25.0, volume=10_000_000),
            make_snapshot(symbol="C", daily_change_pct=12.0),
        ]
        signals = self.strategy.generate_signals(candidates)

        assert len(signals) == 3
        # Strongest should be first
        assert signals[0].stock_snapshot.symbol == "B"

    def test_rsi_calculation(self):
        """RSI calculation should work correctly."""
        # Create ascending price bars (RSI should be high)
        bars = [{"close": 100 + i * 2} for i in range(20)]
        rsi = MeanReversionPutStrategy._calculate_rsi(bars)

        assert rsi is not None
        assert rsi > 70  # Should be overbought with steady rise

    def test_rsi_insufficient_data(self):
        """RSI with insufficient data should return None."""
        bars = [{"close": 100 + i} for i in range(5)]
        rsi = MeanReversionPutStrategy._calculate_rsi(bars)
        assert rsi is None

    def test_entry_reason_populated(self):
        """Signals should have descriptive entry reasons."""
        candidates = [make_snapshot(daily_change_pct=20.0, volume=8_000_000)]
        signals = self.strategy.generate_signals(candidates)

        assert len(signals) == 1
        assert signals[0].entry_reason
        assert "spike" in signals[0].entry_reason.lower()

    def test_pullback_detection(self):
        """Pullback from high should add to signal score."""
        # Price pulled back 5% from high
        candidates = [make_snapshot(price=247.0, high=260.0, daily_change_pct=15.0)]
        signals = self.strategy.generate_signals(candidates)

        assert len(signals) == 1
        assert "pullback" in signals[0].entry_reason.lower()

    def test_empty_candidates(self):
        """Empty candidate list should return empty signals."""
        signals = self.strategy.generate_signals([])
        assert len(signals) == 0
