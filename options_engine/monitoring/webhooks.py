"""Webhook notification system for trade events."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

import aiohttp
import structlog

from options_engine.core.config import WebhookConfig

logger = structlog.get_logger(__name__)


class WebhookNotifier:
    """Sends notifications via webhooks (Slack, Discord, etc.)."""

    def __init__(self, config: WebhookConfig, webhook_url: str = ""):
        self.config = config
        self.url = webhook_url or config.url
        self.enabled = config.enabled and bool(self.url)

    async def notify(self, event: str, data: dict) -> None:
        """Send a notification if the event type is configured."""
        if not self.enabled:
            return

        if event not in self.config.events:
            return

        payload = self._format_payload(event, data)

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.url,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    if resp.status != 200:
                        logger.warning(
                            "webhook_failed",
                            status=resp.status,
                            event=event,
                        )
        except Exception as e:
            logger.warning("webhook_error", event=event, error=str(e))

    def _format_payload(self, event: str, data: dict) -> dict:
        """Format the webhook payload. Works for Slack and Discord."""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        icon = {
            "trade_opened": "🟢",
            "trade_closed": "🔴",
            "stop_triggered": "⚠️",
            "circuit_breaker": "🚨",
            "error": "❌",
        }.get(event, "📊")

        # Build message text
        lines = [f"{icon} **{event.upper()}** | {timestamp}"]
        for key, value in data.items():
            lines.append(f"  {key}: {value}")

        text = "\n".join(lines)

        # Slack format
        return {
            "text": text,
            "content": text,  # Discord compatibility
        }
