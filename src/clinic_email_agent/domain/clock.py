"""Clock port and the fixed demo clock of the clinic.

All instants handled by the domain are timezone-aware in
``America/Guayaquil`` (UTC-5, no DST). Naive datetimes are rejected.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Protocol, runtime_checkable
from zoneinfo import ZoneInfo

CLINIC_TZ = ZoneInfo("America/Guayaquil")
DEMO_NOW = datetime(2026, 12, 1, 9, 0, tzinfo=CLINIC_TZ)


@runtime_checkable
class Clock(Protocol):
    """Source of the current instant."""

    def now(self) -> datetime:
        """Return the current aware instant in the clinic timezone."""
        ...


def ensure_aware(value: datetime) -> datetime:
    """Return ``value`` in the clinic timezone, rejecting naive datetimes."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("datetime must be timezone-aware")
    return value.astimezone(CLINIC_TZ)


class SystemClock:
    """Wall-clock implementation for production use."""

    def now(self) -> datetime:
        return datetime.now(tz=CLINIC_TZ)


class FixedClock:
    """Deterministic clock used by demos, tests and the evaluation suite."""

    def __init__(self, now: datetime) -> None:
        self._now = ensure_aware(now)

    def now(self) -> datetime:
        return self._now

    def advance(
        self,
        *,
        minutes: int = 0,
        hours: int = 0,
        days: int = 0,
    ) -> None:
        self._now += timedelta(minutes=minutes, hours=hours, days=days)
