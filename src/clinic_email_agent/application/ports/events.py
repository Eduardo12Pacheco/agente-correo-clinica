"""Typed event bus port (D35, S52).

Application services publish domain events without knowing whether the sink is
the SSE stream, a test recorder or a no-op. The event names are the ones listed
in D35 (``draft.created``, ``mail.received`` ...) plus the policy events this
task audits.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class EventBusPort(Protocol):
    """Publish one typed event to every subscriber."""

    def publish(self, type: str, data: Mapping[str, Any]) -> None:
        """Publish ``data`` under the event type ``type``."""
        ...


__all__ = ["EventBusPort"]
