"""Small event-bus helpers shared by application services."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from clinic_email_agent.application.ports.events import EventBusPort


class _NullEventBus:
    """Sink used when the caller does not care about events (CLI, unit tests)."""

    def publish(self, type: str, data: Mapping[str, Any]) -> None:
        del type, data


_NULL = _NullEventBus()


def null_event_bus() -> EventBusPort:
    """Return a shared no-op event bus."""
    return _NULL


__all__ = ["null_event_bus"]
