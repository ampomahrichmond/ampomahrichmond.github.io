"""Configuration management for the Options Trading Engine."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings


class PositionSizingConfig(BaseModel):
    method: str = "fixed_risk"
    max_risk_per_trade_pct: float = 2.0
    max_portfolio_allocation_pct: float = 50.0
    fixed_amount_per_trade: float = 500.0
    kelly_fraction: float = 0.25


class OptionsSelectionConfig(BaseModel):
    type: str = "put"
    expiry_target: str = "next_weekly"
    target_dte_min: int = 5
    target_dte_max: int = 12
    strike_selection: str = "otm"
    otm_pct: float = 3.0
    min_open_interest: int = 100
    min_volume: int = 50
    max_bid_ask_spread_pct: float = 10.0
    max_implied_volatility: float = 200.0
    min_implied_volatility: float = 20.0
    prefer_delta_range: list[float] = Field(default_factory=lambda: [-0.40, -0.25])


class EntryConfig(BaseModel):
    use_rsi: bool = True
    rsi_overbought_threshold: int = 70
    use_volume_confirmation: bool = True
    volume_surge_multiplier: float = 2.0
    no_entry_before: str = "09:45"
    no_entry_after: str = "15:30"
    require_pullback: bool = False
    pullback_pct: float = 1.0


class StrategyConfig(BaseModel):
    name: str = "mean_reversion_put"
    description: str = "Buy PUTs on top daily gainers expecting reversion"
    position_sizing: PositionSizingConfig = Field(default_factory=PositionSizingConfig)
    options: OptionsSelectionConfig = Field(default_factory=OptionsSelectionConfig)
    entry: EntryConfig = Field(default_factory=EntryConfig)


class ScannerConfig(BaseModel):
    initial_scan_size: int = 100
    top_n_select: int = 15
    min_daily_change_pct: float = 5.0
    max_daily_change_pct: float = 80.0
    min_avg_volume: int = 500000
    min_price: float = 5.0
    max_price: float = 500.0
    min_market_cap_millions: float = 500.0
    excluded_sectors: list[str] = Field(default_factory=list)
    require_options: bool = True
    scan_interval_minutes: int = 15
    data_source: str = "alpaca"


class AdaptiveTrailingTier(BaseModel):
    profit_above_pct: float
    trail_pct: float


class AdaptiveTrailingConfig(BaseModel):
    enabled: bool = True
    tiers: list[AdaptiveTrailingTier] = Field(default_factory=lambda: [
        AdaptiveTrailingTier(profit_above_pct=10.0, trail_pct=15.0),
        AdaptiveTrailingTier(profit_above_pct=25.0, trail_pct=10.0),
        AdaptiveTrailingTier(profit_above_pct=50.0, trail_pct=7.0),
        AdaptiveTrailingTier(profit_above_pct=100.0, trail_pct=5.0),
    ])


class TimeDecayTighteningConfig(BaseModel):
    enabled: bool = True
    start_dte: int = 3
    tighten_factor: float = 0.8


class TrailingStopConfig(BaseModel):
    enabled: bool = True
    initial_stop_pct: float = 25.0
    activation_profit_pct: float = 10.0
    trail_pct: float = 15.0
    adaptive_trailing: AdaptiveTrailingConfig = Field(default_factory=AdaptiveTrailingConfig)
    time_decay_tightening: TimeDecayTighteningConfig = Field(
        default_factory=TimeDecayTighteningConfig
    )


class CircuitBreakerConfig(BaseModel):
    enabled: bool = True
    consecutive_losses: int = 5
    cooldown_minutes: int = 120


class RiskConfig(BaseModel):
    max_daily_loss_pct: float = 5.0
    max_weekly_loss_pct: float = 10.0
    max_drawdown_pct: float = 15.0
    max_open_positions: int = 15
    max_positions_per_sector: int = 3
    max_correlation: float = 0.7
    auto_close_on_expiry_day: bool = True
    auto_close_minutes_before_close: int = 30
    circuit_breaker: CircuitBreakerConfig = Field(default_factory=CircuitBreakerConfig)


class PrometheusConfig(BaseModel):
    enabled: bool = True
    port: int = 9090


class WebhookConfig(BaseModel):
    enabled: bool = False
    url: str = ""
    events: list[str] = Field(default_factory=lambda: [
        "trade_opened", "trade_closed", "stop_triggered", "circuit_breaker", "error"
    ])


class MonitoringConfig(BaseModel):
    dashboard_refresh_sec: int = 5
    log_level: str = "INFO"
    log_file: str = "logs/trading_engine.log"
    log_rotation: str = "50MB"
    prometheus: PrometheusConfig = Field(default_factory=PrometheusConfig)
    webhooks: WebhookConfig = Field(default_factory=WebhookConfig)


class AlpacaConfig(BaseModel):
    base_url: str = "https://paper-api.alpaca.markets"
    data_feed: str = "iex"
    options_api_version: str = "v2"


class EngineConfig(BaseModel):
    name: str = "OptionsAlphaEngine"
    mode: str = "paper"
    timezone: str = "US/Eastern"
    max_concurrent_positions: int = 15
    heartbeat_interval_sec: int = 30
    shutdown_grace_period_sec: int = 60


class AppConfig(BaseModel):
    """Root configuration for the entire application."""
    engine: EngineConfig = Field(default_factory=EngineConfig)
    scanner: ScannerConfig = Field(default_factory=ScannerConfig)
    strategy: StrategyConfig = Field(default_factory=StrategyConfig)
    trailing_stop: TrailingStopConfig = Field(default_factory=TrailingStopConfig)
    risk: RiskConfig = Field(default_factory=RiskConfig)
    monitoring: MonitoringConfig = Field(default_factory=MonitoringConfig)
    alpaca: AlpacaConfig = Field(default_factory=AlpacaConfig)

    @classmethod
    def from_yaml(cls, path: str | Path) -> AppConfig:
        """Load configuration from a YAML file."""
        with open(path) as f:
            data = yaml.safe_load(f)
        return cls(**data)

    @classmethod
    def load(cls, config_path: Optional[str] = None) -> AppConfig:
        """Load config from env var, argument, or default path."""
        path = config_path or os.getenv("CONFIG_PATH", "config/default_config.yaml")
        p = Path(path)
        if p.exists():
            return cls.from_yaml(p)
        return cls()

    def is_paper(self) -> bool:
        return self.engine.mode == "paper"

    def is_live(self) -> bool:
        return self.engine.mode == "live"


class Credentials(BaseSettings):
    """API credentials loaded from environment variables."""
    alpaca_api_key: str = ""
    alpaca_secret_key: str = ""
    trading_mode: str = "paper"
    webhook_url: str = ""
    config_path: str = "config/default_config.yaml"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}
