"""Strategy Registry - Pluggable strategy architecture."""

from __future__ import annotations

from typing import Protocol, Optional

from options_engine.core.config import AppConfig
from options_engine.core.models import StockSnapshot, TradeSignal


class TradingStrategy(Protocol):
    """Protocol for all trading strategies."""

    def generate_signals(
        self,
        candidates: list[StockSnapshot],
        historical_data: Optional[dict[str, list[dict]]] = None,
    ) -> list[TradeSignal]: ...


class StrategyRegistry:
    """Registry for pluggable trading strategies."""

    _strategies: dict[str, type] = {}

    @classmethod
    def register(cls, name: str, strategy_class: type) -> None:
        cls._strategies[name] = strategy_class

    @classmethod
    def get(cls, name: str, config: AppConfig) -> TradingStrategy:
        if name not in cls._strategies:
            raise ValueError(
                f"Unknown strategy: {name}. Available: {list(cls._strategies.keys())}"
            )
        return cls._strategies[name](config)

    @classmethod
    def available(cls) -> list[str]:
        return list(cls._strategies.keys())


# Register built-in strategies
def _register_builtins() -> None:
    from options_engine.strategies.mean_reversion_put import MeanReversionPutStrategy

    StrategyRegistry.register("mean_reversion_put", MeanReversionPutStrategy)


_register_builtins()
