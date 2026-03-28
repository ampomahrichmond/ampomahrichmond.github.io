"""Mean Reversion PUT Strategy - Core strategy implementation."""

from __future__ import annotations

from datetime import datetime, time
from typing import Optional

import numpy as np
import structlog

from options_engine.core.config import AppConfig
from options_engine.core.models import (
    StockSnapshot,
    TradeSignal,
    OptionType,
    SignalStrength,
)

logger = structlog.get_logger(__name__)


class MeanReversionPutStrategy:
    """
    Mean Reversion PUT Strategy.

    Theory: Stocks that spike significantly in a single day tend to revert.
    We buy PUTs on top daily gainers expecting a pullback.

    Signal generation pipeline:
    1. Filter top gainers from scanner results
    2. Apply RSI confirmation (overbought = stronger signal)
    3. Apply volume surge confirmation
    4. Apply time-of-day filters
    5. Score and rank signals
    """

    def __init__(self, config: AppConfig):
        self.config = config
        self.strategy_config = config.strategy
        self.entry_config = config.strategy.entry
        self._signals_generated: int = 0

    def generate_signals(
        self,
        candidates: list[StockSnapshot],
        historical_data: Optional[dict[str, list[dict]]] = None,
    ) -> list[TradeSignal]:
        """
        Generate trading signals from scanner candidates.

        Args:
            candidates: Top stocks from scanner
            historical_data: Optional dict of symbol -> historical bars for RSI calc

        Returns:
            List of TradeSignals ranked by strength
        """
        # Time-of-day check
        if not self._is_valid_trading_time():
            logger.debug("outside_trading_window")
            return []

        signals = []
        for snap in candidates:
            signal = self._evaluate_candidate(snap, historical_data)
            if signal:
                signals.append(signal)

        # Sort by strength (STRONG > MODERATE > WEAK), then by change %
        strength_order = {SignalStrength.STRONG: 0, SignalStrength.MODERATE: 1, SignalStrength.WEAK: 2}
        signals.sort(
            key=lambda s: (strength_order.get(s.strength, 3), -s.stock_snapshot.daily_change_pct)
        )

        self._signals_generated += len(signals)

        logger.info(
            "signals_generated",
            count=len(signals),
            strong=sum(1 for s in signals if s.strength == SignalStrength.STRONG),
            moderate=sum(1 for s in signals if s.strength == SignalStrength.MODERATE),
            weak=sum(1 for s in signals if s.strength == SignalStrength.WEAK),
        )

        return signals

    def _evaluate_candidate(
        self,
        snap: StockSnapshot,
        historical_data: Optional[dict[str, list[dict]]] = None,
    ) -> Optional[TradeSignal]:
        """Evaluate a single candidate stock for signal generation."""
        score = 0
        reasons = []

        # Base score from daily change %
        change = snap.daily_change_pct
        if change >= 20:
            score += 40
            reasons.append(f"massive_spike_{change:.1f}%")
        elif change >= 15:
            score += 35
            reasons.append(f"large_spike_{change:.1f}%")
        elif change >= 10:
            score += 30
            reasons.append(f"strong_spike_{change:.1f}%")
        elif change >= 5:
            score += 20
            reasons.append(f"moderate_spike_{change:.1f}%")
        else:
            return None  # Below threshold

        # RSI check
        rsi = None
        if self.entry_config.use_rsi and historical_data and snap.symbol in historical_data:
            rsi = self._calculate_rsi(historical_data[snap.symbol])
            if rsi is not None:
                if rsi >= self.entry_config.rsi_overbought_threshold:
                    score += 30
                    reasons.append(f"rsi_overbought_{rsi:.0f}")
                elif rsi >= 60:
                    score += 15
                    reasons.append(f"rsi_elevated_{rsi:.0f}")
                elif rsi < 40:
                    score -= 20  # Penalize if already oversold
                    reasons.append(f"rsi_low_{rsi:.0f}")

        # Volume confirmation
        volume_surge = None
        if self.entry_config.use_volume_confirmation:
            if snap.avg_volume > 0:
                volume_surge = snap.volume / snap.avg_volume
                if volume_surge >= self.entry_config.volume_surge_multiplier:
                    score += 20
                    reasons.append(f"volume_surge_{volume_surge:.1f}x")
                elif volume_surge >= 1.5:
                    score += 10
                    reasons.append(f"volume_elevated_{volume_surge:.1f}x")
            elif snap.volume > 1_000_000:
                score += 10
                reasons.append("high_absolute_volume")

        # Pullback check (if price has already started pulling back from high)
        if snap.high > 0 and snap.price < snap.high:
            pullback = ((snap.high - snap.price) / snap.high) * 100
            if pullback >= 1.0:
                score += 15
                reasons.append(f"pullback_started_{pullback:.1f}%")

        # Determine signal strength
        if score >= 70:
            strength = SignalStrength.STRONG
        elif score >= 45:
            strength = SignalStrength.MODERATE
        elif score >= 25:
            strength = SignalStrength.WEAK
        else:
            return None

        signal = TradeSignal(
            symbol=snap.symbol,
            signal_type=OptionType.PUT,
            strength=strength,
            stock_snapshot=snap,
            entry_reason=" | ".join(reasons),
            rsi=rsi,
            volume_surge=volume_surge,
        )

        logger.debug(
            "signal_generated",
            symbol=snap.symbol,
            strength=strength.value,
            score=score,
            reasons=reasons,
        )

        return signal

    def _is_valid_trading_time(self) -> bool:
        """Check if current time is within the trading window."""
        now = datetime.now()
        current_time = now.time()

        # Parse configured times
        no_before = self._parse_time(self.entry_config.no_entry_before)
        no_after = self._parse_time(self.entry_config.no_entry_after)

        if no_before and current_time < no_before:
            return False
        if no_after and current_time > no_after:
            return False

        return True

    @staticmethod
    def _parse_time(time_str: str) -> Optional[time]:
        """Parse a time string like '09:45' into a time object."""
        try:
            parts = time_str.split(":")
            return time(int(parts[0]), int(parts[1]))
        except (ValueError, IndexError):
            return None

    @staticmethod
    def _calculate_rsi(bars: list[dict], period: int = 14) -> Optional[float]:
        """
        Calculate RSI from historical bars.

        Uses the standard Wilder smoothing method.
        """
        if len(bars) < period + 1:
            return None

        closes = [b["close"] for b in bars]
        deltas = np.diff(closes)

        gains = np.where(deltas > 0, deltas, 0.0)
        losses = np.where(deltas < 0, -deltas, 0.0)

        # Initial averages
        avg_gain = np.mean(gains[:period])
        avg_loss = np.mean(losses[:period])

        # Wilder smoothing
        for i in range(period, len(gains)):
            avg_gain = (avg_gain * (period - 1) + gains[i]) / period
            avg_loss = (avg_loss * (period - 1) + losses[i]) / period

        if avg_loss == 0:
            return 100.0

        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        return round(rsi, 2)

    @property
    def signals_generated_count(self) -> int:
        return self._signals_generated
