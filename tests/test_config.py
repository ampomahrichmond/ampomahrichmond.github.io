"""Tests for configuration loading."""

import pytest

from options_engine.core.config import AppConfig


class TestAppConfig:
    def test_default_config(self):
        """Default config should load without errors."""
        config = AppConfig()
        assert config.engine.mode == "paper"
        assert config.strategy.name == "mean_reversion_put"
        assert config.scanner.top_n_select == 15

    def test_yaml_loading(self):
        """Should load from YAML file."""
        config = AppConfig.from_yaml("config/default_config.yaml")
        assert config.engine.name == "OptionsAlphaEngine"
        assert config.trailing_stop.enabled is True

    def test_trailing_stop_tiers(self):
        """Adaptive trailing tiers should be configured."""
        config = AppConfig()
        tiers = config.trailing_stop.adaptive_trailing.tiers
        assert len(tiers) >= 3
        # Should be in ascending profit order
        for i in range(1, len(tiers)):
            assert tiers[i].profit_above_pct > tiers[i - 1].profit_above_pct

    def test_is_paper(self):
        config = AppConfig()
        assert config.is_paper()
        assert not config.is_live()

    def test_risk_defaults(self):
        config = AppConfig()
        assert config.risk.max_daily_loss_pct == 5.0
        assert config.risk.max_open_positions == 15
        assert config.risk.circuit_breaker.enabled is True
