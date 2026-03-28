"""Adaptive Trailing Stop Loss Engine."""

from __future__ import annotations

from datetime import date

import structlog

from options_engine.core.config import TrailingStopConfig
from options_engine.core.models import Position, PositionStatus

logger = structlog.get_logger(__name__)


class TrailingStopEngine:
    """
    Industrial-grade trailing stop loss engine with adaptive tightening.

    Features:
    - Initial hard stop from entry
    - Activation threshold before trailing begins
    - Adaptive trailing tiers (tighter stops at higher profits)
    - Time-decay tightening as expiration approaches
    - Per-position stop tracking
    """

    def __init__(self, config: TrailingStopConfig):
        self.config = config

    def update_stop(self, position: Position) -> tuple[bool, str]:
        """
        Update the trailing stop for a position.

        Returns:
            (should_close, reason) - True if stop was triggered
        """
        if not self.config.enabled:
            return False, ""

        if position.status != PositionStatus.OPEN:
            return False, ""

        current_price = position.current_price
        entry_price = position.entry_price

        if current_price <= 0 or entry_price <= 0:
            return False, ""

        # Calculate current profit %
        profit_pct = ((current_price - entry_price) / entry_price) * 100

        # Track highest price
        if current_price > position.highest_price:
            position.highest_price = current_price

        # Determine the effective trail percentage
        trail_pct = self._get_effective_trail_pct(profit_pct, position)

        # Calculate new stop price
        new_stop = self._calculate_stop_price(position, trail_pct, profit_pct)

        # Only ratchet up - never lower the stop
        if new_stop > position.stop_price:
            old_stop = position.stop_price
            position.stop_price = new_stop
            position.trail_pct = trail_pct

            logger.debug(
                "stop_updated",
                position_id=position.id,
                symbol=position.symbol,
                old_stop=round(old_stop, 4),
                new_stop=round(new_stop, 4),
                trail_pct=round(trail_pct, 2),
                profit_pct=round(profit_pct, 2),
                current=round(current_price, 4),
                highest=round(position.highest_price, 4),
            )

        # Check if stop is triggered
        if current_price <= position.stop_price:
            reason = self._get_stop_reason(profit_pct, trail_pct)
            logger.info(
                "stop_triggered",
                position_id=position.id,
                symbol=position.symbol,
                current_price=round(current_price, 4),
                stop_price=round(position.stop_price, 4),
                profit_pct=round(profit_pct, 2),
                reason=reason,
            )
            return True, reason

        return False, ""

    def _get_effective_trail_pct(self, profit_pct: float, position: Position) -> float:
        """
        Determine the effective trailing stop percentage.

        Considers:
        1. Base trail percentage
        2. Adaptive tiers based on profit level
        3. Time-decay tightening near expiration
        """
        # Start with base trail
        trail_pct = self.config.trail_pct

        # If profit hasn't reached activation threshold, use initial stop
        if profit_pct < self.config.activation_profit_pct:
            return self.config.initial_stop_pct

        # Apply adaptive trailing tiers
        if self.config.adaptive_trailing.enabled:
            tiers = sorted(
                self.config.adaptive_trailing.tiers,
                key=lambda t: t.profit_above_pct,
                reverse=True,
            )
            for tier in tiers:
                if profit_pct >= tier.profit_above_pct:
                    trail_pct = tier.trail_pct
                    break

        # Apply time-decay tightening
        if self.config.time_decay_tightening.enabled:
            trail_pct = self._apply_time_decay(trail_pct, position)

        return trail_pct

    def _apply_time_decay(self, trail_pct: float, position: Position) -> float:
        """Tighten the trail as expiration approaches."""
        td_config = self.config.time_decay_tightening
        dte = position.dte

        if dte <= td_config.start_dte:
            # Apply tightening factor for each day within the window
            days_in_window = td_config.start_dte - dte
            factor = td_config.tighten_factor ** (days_in_window + 1)
            tightened = trail_pct * factor

            logger.debug(
                "time_decay_tightening",
                position_id=position.id,
                dte=dte,
                original_trail=round(trail_pct, 2),
                tightened_trail=round(tightened, 2),
                factor=round(factor, 4),
            )
            return max(tightened, 2.0)  # Floor at 2% to avoid whipsaws

        return trail_pct

    def _calculate_stop_price(
        self, position: Position, trail_pct: float, profit_pct: float
    ) -> float:
        """
        Calculate the stop price based on trailing distance.

        Uses highest price as the anchor point once trailing is activated.
        """
        if profit_pct < self.config.activation_profit_pct:
            # Before activation: fixed stop from entry
            return position.entry_price * (1 - self.config.initial_stop_pct / 100)

        # After activation: trail from highest price
        stop = position.highest_price * (1 - trail_pct / 100)
        return max(stop, 0.01)  # Never go below 0.01

    def _get_stop_reason(self, profit_pct: float, trail_pct: float) -> str:
        """Generate a descriptive stop reason."""
        if profit_pct > 0:
            return f"trailing_stop_profit_{profit_pct:.1f}pct_trail_{trail_pct:.1f}pct"
        return f"stop_loss_{profit_pct:.1f}pct"

    def get_stop_summary(self, position: Position) -> dict:
        """Get stop loss status for a position."""
        if position.entry_price <= 0:
            return {"status": "invalid"}

        profit_pct = ((position.current_price - position.entry_price) / position.entry_price) * 100
        trail_pct = self._get_effective_trail_pct(profit_pct, position)
        is_trailing = profit_pct >= self.config.activation_profit_pct

        return {
            "position_id": position.id,
            "symbol": position.symbol,
            "current_price": round(position.current_price, 4),
            "entry_price": round(position.entry_price, 4),
            "highest_price": round(position.highest_price, 4),
            "stop_price": round(position.stop_price, 4),
            "profit_pct": round(profit_pct, 2),
            "trail_pct": round(trail_pct, 2),
            "is_trailing": is_trailing,
            "dte": position.dte,
            "distance_to_stop_pct": round(
                ((position.current_price - position.stop_price) / position.current_price) * 100, 2
            )
            if position.current_price > 0
            else 0,
        }
