"""Market Scanner - Finds top performing stocks by daily change percentage."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

import numpy as np
import structlog

from options_engine.api.alpaca_client import AlpacaClient
from options_engine.core.config import AppConfig
from options_engine.core.models import StockSnapshot

logger = structlog.get_logger(__name__)


class MarketScanner:
    """
    Scans the market for top daily gainers and filters them for options trading.

    Pipeline:
    1. Fetch all tradeable US equities from Alpaca
    2. Get real-time snapshots with daily change %
    3. Filter by configurable criteria (price, volume, change %, etc.)
    4. Rank by daily change % (descending)
    5. Verify options availability
    6. Return top N candidates
    """

    def __init__(self, config: AppConfig, client: AlpacaClient):
        self.config = config
        self.scanner_config = config.scanner
        self.client = client
        self._symbol_cache: list[str] = []
        self._cache_time: Optional[datetime] = None
        self._last_scan_results: list[StockSnapshot] = []

    async def scan(self) -> list[StockSnapshot]:
        """
        Execute full scan pipeline. Returns top N stocks ranked by daily change %.
        """
        logger.info("scan_started")

        # Step 1: Get universe of tradeable symbols
        symbols = self._get_symbol_universe()
        logger.info("universe_loaded", count=len(symbols))

        # Step 2: Get snapshots in batches
        all_snapshots = self.client.get_snapshots(symbols)
        logger.info("snapshots_fetched", count=len(all_snapshots))

        # Step 3: Filter candidates
        candidates = self._filter_candidates(list(all_snapshots.values()))
        logger.info("candidates_filtered", count=len(candidates))

        # Step 4: Rank by daily change % (highest first)
        candidates.sort(key=lambda s: s.daily_change_pct, reverse=True)

        # Step 5: Take top N * 2 (to allow for options filtering)
        pre_filter = candidates[: self.scanner_config.top_n_select * 2]

        # Step 6: Filter for options availability
        if self.scanner_config.require_options:
            optionable = self._filter_optionable(pre_filter)
        else:
            optionable = pre_filter

        # Step 7: Final selection
        final = optionable[: self.scanner_config.top_n_select]
        self._last_scan_results = final

        logger.info(
            "scan_completed",
            total_scanned=len(all_snapshots),
            candidates=len(candidates),
            optionable=len(optionable),
            selected=len(final),
            top_symbol=final[0].symbol if final else None,
            top_change=final[0].daily_change_pct if final else None,
        )

        return final

    def _get_symbol_universe(self) -> list[str]:
        """Get cached or fresh list of tradeable symbols."""
        now = datetime.utcnow()
        # Refresh cache every 24 hours
        if (
            self._symbol_cache
            and self._cache_time
            and (now - self._cache_time).total_seconds() < 86400
        ):
            return self._symbol_cache

        self._symbol_cache = self.client.get_tradeable_assets()
        self._cache_time = now
        return self._symbol_cache

    def _filter_candidates(self, snapshots: list[StockSnapshot]) -> list[StockSnapshot]:
        """Apply all configured filters to snapshots."""
        cfg = self.scanner_config
        filtered = []

        for snap in snapshots:
            # Daily change % range
            if snap.daily_change_pct < cfg.min_daily_change_pct:
                continue
            if snap.daily_change_pct > cfg.max_daily_change_pct:
                continue

            # Price range
            if snap.price < cfg.min_price or snap.price > cfg.max_price:
                continue

            # Volume filter (use current volume as proxy if avg not available)
            if snap.volume < cfg.min_avg_volume:
                continue

            # Market cap filter
            if cfg.min_market_cap_millions > 0 and snap.market_cap > 0:
                if snap.market_cap < cfg.min_market_cap_millions * 1_000_000:
                    continue

            # Sector exclusion
            if snap.sector and snap.sector in cfg.excluded_sectors:
                continue

            filtered.append(snap)

        return filtered

    def _filter_optionable(self, candidates: list[StockSnapshot]) -> list[StockSnapshot]:
        """Check which candidates have tradeable options."""
        optionable = []
        for snap in candidates:
            try:
                if self.client.has_options(snap.symbol):
                    optionable.append(snap)
                    logger.debug("options_available", symbol=snap.symbol)
                else:
                    logger.debug("no_options", symbol=snap.symbol)
            except Exception as e:
                logger.warning("options_check_error", symbol=snap.symbol, error=str(e))
                continue

        return optionable

    @property
    def last_results(self) -> list[StockSnapshot]:
        """Get the results from the last scan."""
        return self._last_scan_results

    def get_scan_summary(self) -> dict:
        """Get a summary of the last scan for monitoring."""
        results = self._last_scan_results
        if not results:
            return {"status": "no_results", "count": 0}

        changes = [s.daily_change_pct for s in results]
        return {
            "status": "ok",
            "count": len(results),
            "symbols": [s.symbol for s in results],
            "avg_change_pct": round(float(np.mean(changes)), 2),
            "max_change_pct": round(max(changes), 2),
            "min_change_pct": round(min(changes), 2),
        }
