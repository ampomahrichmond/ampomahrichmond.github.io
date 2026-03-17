"""Options Chain Analyzer - Selects optimal contracts for trading."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

import structlog

from options_engine.api.alpaca_client import AlpacaClient
from options_engine.core.config import AppConfig
from options_engine.core.models import (
    OptionsContract,
    OptionType,
    StockSnapshot,
)

logger = structlog.get_logger(__name__)


class OptionsAnalyzer:
    """
    Analyzes options chains and selects optimal contracts based on strategy config.

    Selection criteria:
    - Expiration targeting (next weekly, specific DTE range)
    - Strike selection (ATM, OTM by configured %)
    - Liquidity filters (volume, open interest, spread)
    - Greeks-based filtering (delta range, IV bounds)
    """

    def __init__(self, config: AppConfig, client: AlpacaClient):
        self.config = config
        self.opts_config = config.strategy.options
        self.client = client

    def find_optimal_contract(
        self, snapshot: StockSnapshot
    ) -> Optional[OptionsContract]:
        """
        Find the best options contract for a given stock.

        Returns the optimal contract or None if no suitable contract found.
        """
        symbol = snapshot.symbol
        current_price = snapshot.price

        # Determine target expiration range
        exp_start, exp_end = self._get_expiration_range()

        # Determine strike range
        strike_low, strike_high = self._get_strike_range(current_price)

        # Fetch the chain
        option_type = self.opts_config.type  # "put" or "call"
        chain = self.client.get_options_chain(
            underlying=symbol,
            expiration_date_gte=exp_start,
            expiration_date_lte=exp_end,
            option_type=option_type,
            strike_price_gte=strike_low,
            strike_price_lte=strike_high,
        )

        if not chain:
            logger.info("no_contracts_found", symbol=symbol)
            return None

        # Apply filters
        filtered = self._apply_filters(chain)
        if not filtered:
            logger.info("no_contracts_after_filter", symbol=symbol, pre_filter=len(chain))
            return None

        # Score and rank contracts
        scored = self._score_contracts(filtered, current_price)
        if not scored:
            return None

        best = scored[0]
        logger.info(
            "optimal_contract_selected",
            symbol=symbol,
            contract=best.symbol,
            strike=best.strike,
            expiration=best.expiration.isoformat(),
            dte=best.dte,
            mid_price=best.mid_price,
        )
        return best

    def _get_expiration_range(self) -> tuple[date, date]:
        """Calculate the target expiration date range."""
        today = date.today()
        target = self.opts_config.expiry_target

        if target == "next_weekly":
            # Find next Friday that's at least target_dte_min days away
            min_exp = today + timedelta(days=self.opts_config.target_dte_min)
            max_exp = today + timedelta(days=self.opts_config.target_dte_max)
            return min_exp, max_exp

        elif target == "next_monthly":
            # Third Friday of next month
            min_exp = today + timedelta(days=14)
            max_exp = today + timedelta(days=45)
            return min_exp, max_exp

        else:
            # specific_dte - use min/max DTE directly
            min_exp = today + timedelta(days=self.opts_config.target_dte_min)
            max_exp = today + timedelta(days=self.opts_config.target_dte_max)
            return min_exp, max_exp

    def _get_strike_range(self, current_price: float) -> tuple[float, float]:
        """Calculate the target strike price range."""
        selection = self.opts_config.strike_selection
        otm_pct = self.opts_config.otm_pct / 100.0

        if selection == "atm":
            # Within 1% of current price
            margin = current_price * 0.01
            return current_price - margin, current_price + margin

        elif selection == "otm":
            if self.opts_config.type == "put":
                # For PUTs, OTM = below current price
                strike_target = current_price * (1 - otm_pct)
                margin = current_price * 0.05  # 5% range around target
                return strike_target - margin, current_price
            else:
                # For CALLs, OTM = above current price
                strike_target = current_price * (1 + otm_pct)
                margin = current_price * 0.05
                return current_price, strike_target + margin

        elif selection == "itm":
            if self.opts_config.type == "put":
                # For PUTs, ITM = above current price
                strike_target = current_price * (1 + otm_pct)
                margin = current_price * 0.05
                return current_price, strike_target + margin
            else:
                # For CALLs, ITM = below current price
                strike_target = current_price * (1 - otm_pct)
                margin = current_price * 0.05
                return strike_target - margin, current_price

        # Fallback: wide range
        return current_price * 0.85, current_price * 1.15

    def _apply_filters(self, contracts: list[OptionsContract]) -> list[OptionsContract]:
        """Apply liquidity and quality filters to the chain."""
        cfg = self.opts_config
        filtered = []

        for c in contracts:
            # DTE range
            if c.dte < cfg.target_dte_min or c.dte > cfg.target_dte_max:
                continue

            # Open interest minimum
            if c.open_interest < cfg.min_open_interest:
                continue

            # Volume minimum
            if c.volume > 0 and c.volume < cfg.min_volume:
                continue

            # Bid-ask spread check
            if c.bid > 0 and c.ask > 0:
                if c.spread_pct > cfg.max_bid_ask_spread_pct:
                    continue

            # IV bounds
            if c.implied_volatility > 0:
                if c.implied_volatility > cfg.max_implied_volatility:
                    continue
                if c.implied_volatility < cfg.min_implied_volatility:
                    continue

            # Delta range (for PUTs, delta is negative)
            if c.delta != 0:
                delta_range = cfg.prefer_delta_range
                if delta_range and len(delta_range) == 2:
                    if not (delta_range[0] <= c.delta <= delta_range[1]):
                        continue

            filtered.append(c)

        return filtered

    def _score_contracts(
        self, contracts: list[OptionsContract], current_price: float
    ) -> list[OptionsContract]:
        """
        Score and rank contracts by desirability.

        Scoring factors:
        - Proximity to target strike (OTM %)
        - Liquidity (volume * open_interest)
        - Tight spread
        - Favorable DTE
        """
        if not contracts:
            return []

        target_otm_pct = self.opts_config.otm_pct / 100.0
        scored = []

        for c in contracts:
            score = 0.0

            # Strike proximity score (0-30 points)
            if self.opts_config.type == "put":
                ideal_strike = current_price * (1 - target_otm_pct)
            else:
                ideal_strike = current_price * (1 + target_otm_pct)

            strike_diff_pct = abs(c.strike - ideal_strike) / current_price
            strike_score = max(0, 30 - (strike_diff_pct * 1000))
            score += strike_score

            # Liquidity score (0-30 points)
            liq = (c.open_interest + 1) * max(c.volume, 1)
            if liq > 10000:
                score += 30
            elif liq > 5000:
                score += 25
            elif liq > 1000:
                score += 20
            elif liq > 100:
                score += 10

            # Spread score (0-20 points)
            if c.spread_pct > 0:
                if c.spread_pct < 2:
                    score += 20
                elif c.spread_pct < 5:
                    score += 15
                elif c.spread_pct < 10:
                    score += 10

            # DTE score (0-20 points) - prefer middle of range
            target_dte = (self.opts_config.target_dte_min + self.opts_config.target_dte_max) / 2
            dte_diff = abs(c.dte - target_dte)
            dte_score = max(0, 20 - (dte_diff * 3))
            score += dte_score

            scored.append((score, c))

        # Sort by score descending
        scored.sort(key=lambda x: x[0], reverse=True)
        return [c for _, c in scored]

    def get_chain_summary(self, symbol: str) -> dict:
        """Get a summary of available options for a symbol."""
        today = date.today()
        chain = self.client.get_options_chain(
            underlying=symbol,
            expiration_date_gte=today,
            expiration_date_lte=today + timedelta(days=30),
        )
        if not chain:
            return {"symbol": symbol, "contracts": 0, "has_options": False}

        expirations = sorted(set(c.expiration for c in chain))
        strikes = sorted(set(c.strike for c in chain))

        return {
            "symbol": symbol,
            "contracts": len(chain),
            "has_options": True,
            "expirations": [e.isoformat() for e in expirations[:5]],
            "strike_range": [min(strikes), max(strikes)] if strikes else [],
            "puts": sum(1 for c in chain if c.option_type == OptionType.PUT),
            "calls": sum(1 for c in chain if c.option_type == OptionType.CALL),
        }
