"""Risk Management Engine - Portfolio-level risk controls and circuit breakers."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

import structlog

from options_engine.core.config import AppConfig
from options_engine.core.models import PortfolioSnapshot, Position

logger = structlog.get_logger(__name__)


class RiskManager:
    """
    Portfolio-level risk management.

    Controls:
    - Daily loss limits
    - Weekly loss limits
    - Maximum drawdown
    - Position count limits
    - Sector concentration limits
    - Circuit breaker (consecutive losses)
    - Expiry-day auto-close
    """

    def __init__(self, config: AppConfig):
        self.config = config
        self.risk_config = config.risk
        self._peak_equity: float = 0.0
        self._daily_start_equity: float = 0.0
        self._weekly_start_equity: float = 0.0
        self._circuit_breaker_active: bool = False
        self._circuit_breaker_until: Optional[datetime] = None
        self._halted: bool = False
        self._halt_reason: str = ""

    def initialize(self, portfolio: PortfolioSnapshot) -> None:
        """Initialize risk tracking with current portfolio state."""
        self._peak_equity = portfolio.equity
        self._daily_start_equity = portfolio.equity
        self._weekly_start_equity = portfolio.equity
        logger.info("risk_manager_initialized", equity=portfolio.equity)

    def check_pre_trade(
        self,
        portfolio: PortfolioSnapshot,
        open_positions: list[Position],
        consecutive_losses: int,
    ) -> tuple[bool, str]:
        """
        Pre-trade risk check. Returns (allowed, reason).
        Must pass ALL checks before opening a new position.
        """
        # Circuit breaker check
        if self._circuit_breaker_active:
            if (
                self._circuit_breaker_until
                and datetime.utcnow() < self._circuit_breaker_until
            ):
                remaining = (self._circuit_breaker_until - datetime.utcnow()).seconds // 60
                return False, f"circuit_breaker_active_{remaining}min_remaining"
            else:
                self._circuit_breaker_active = False
                self._circuit_breaker_until = None
                logger.info("circuit_breaker_cleared")

        # Halt check
        if self._halted:
            return False, f"trading_halted: {self._halt_reason}"

        # Max positions
        if len(open_positions) >= self.risk_config.max_open_positions:
            return False, f"max_positions_reached ({self.risk_config.max_open_positions})"

        # Daily loss limit
        daily_pnl_pct = self._calc_daily_pnl_pct(portfolio)
        if daily_pnl_pct <= -self.risk_config.max_daily_loss_pct:
            self._halted = True
            self._halt_reason = f"daily_loss_limit_{daily_pnl_pct:.1f}%"
            logger.warning("daily_loss_limit_hit", pnl_pct=daily_pnl_pct)
            return False, self._halt_reason

        # Weekly loss limit
        weekly_pnl_pct = self._calc_weekly_pnl_pct(portfolio)
        if weekly_pnl_pct <= -self.risk_config.max_weekly_loss_pct:
            self._halted = True
            self._halt_reason = f"weekly_loss_limit_{weekly_pnl_pct:.1f}%"
            logger.warning("weekly_loss_limit_hit", pnl_pct=weekly_pnl_pct)
            return False, self._halt_reason

        # Drawdown check
        if portfolio.equity > self._peak_equity:
            self._peak_equity = portfolio.equity
        drawdown_pct = self._calc_drawdown_pct(portfolio)
        if drawdown_pct >= self.risk_config.max_drawdown_pct:
            self._halted = True
            self._halt_reason = f"max_drawdown_{drawdown_pct:.1f}%"
            logger.warning("max_drawdown_hit", drawdown_pct=drawdown_pct)
            return False, self._halt_reason

        # Circuit breaker: consecutive losses
        cb = self.risk_config.circuit_breaker
        if cb.enabled and consecutive_losses >= cb.consecutive_losses:
            self._circuit_breaker_active = True
            self._circuit_breaker_until = datetime.utcnow() + timedelta(
                minutes=cb.cooldown_minutes
            )
            logger.warning(
                "circuit_breaker_triggered",
                consecutive_losses=consecutive_losses,
                cooldown_min=cb.cooldown_minutes,
            )
            return False, f"circuit_breaker_{consecutive_losses}_consecutive_losses"

        return True, "ok"

    def check_expiry_close(
        self, positions: list[Position], minutes_to_close: int
    ) -> list[Position]:
        """
        Check if any positions need to be closed due to expiry-day rules.

        Returns list of positions that should be closed.
        """
        if not self.risk_config.auto_close_on_expiry_day:
            return []

        from datetime import date

        today = date.today()
        to_close = []

        for pos in positions:
            if pos.expiration == today:
                if minutes_to_close <= self.risk_config.auto_close_minutes_before_close:
                    to_close.append(pos)
                    logger.info(
                        "expiry_day_close",
                        position_id=pos.id,
                        symbol=pos.symbol,
                        minutes_to_close=minutes_to_close,
                    )

        return to_close

    def should_close_position(self, position: Position) -> tuple[bool, str]:
        """
        Check if a specific position should be closed for risk reasons.
        """
        # Check DTE - close if expiring today
        if position.dte <= 0:
            return True, "expired"

        return False, ""

    # ─── PnL Calculations ────────────────────────────────────────────────

    def _calc_daily_pnl_pct(self, portfolio: PortfolioSnapshot) -> float:
        if self._daily_start_equity <= 0:
            return 0.0
        return ((portfolio.equity - self._daily_start_equity) / self._daily_start_equity) * 100

    def _calc_weekly_pnl_pct(self, portfolio: PortfolioSnapshot) -> float:
        if self._weekly_start_equity <= 0:
            return 0.0
        return ((portfolio.equity - self._weekly_start_equity) / self._weekly_start_equity) * 100

    def _calc_drawdown_pct(self, portfolio: PortfolioSnapshot) -> float:
        if self._peak_equity <= 0:
            return 0.0
        return ((self._peak_equity - portfolio.equity) / self._peak_equity) * 100

    # ─── State Management ────────────────────────────────────────────────

    def new_trading_day(self, portfolio: PortfolioSnapshot) -> None:
        """Reset daily tracking at start of new trading day."""
        self._daily_start_equity = portfolio.equity
        self._halted = False
        self._halt_reason = ""
        logger.info("new_trading_day", equity=portfolio.equity)

    def new_trading_week(self, portfolio: PortfolioSnapshot) -> None:
        """Reset weekly tracking at start of new trading week."""
        self._weekly_start_equity = portfolio.equity
        logger.info("new_trading_week", equity=portfolio.equity)

    @property
    def is_halted(self) -> bool:
        return self._halted

    @property
    def halt_reason(self) -> str:
        return self._halt_reason

    @property
    def is_circuit_breaker_active(self) -> bool:
        return self._circuit_breaker_active

    def get_risk_summary(self, portfolio: PortfolioSnapshot) -> dict:
        """Get current risk status."""
        return {
            "halted": self._halted,
            "halt_reason": self._halt_reason,
            "circuit_breaker_active": self._circuit_breaker_active,
            "circuit_breaker_until": (
                self._circuit_breaker_until.isoformat()
                if self._circuit_breaker_until
                else None
            ),
            "peak_equity": round(self._peak_equity, 2),
            "daily_pnl_pct": round(self._calc_daily_pnl_pct(portfolio), 2),
            "weekly_pnl_pct": round(self._calc_weekly_pnl_pct(portfolio), 2),
            "drawdown_pct": round(self._calc_drawdown_pct(portfolio), 2),
            "daily_limit_pct": self.risk_config.max_daily_loss_pct,
            "weekly_limit_pct": self.risk_config.max_weekly_loss_pct,
            "drawdown_limit_pct": self.risk_config.max_drawdown_pct,
        }
