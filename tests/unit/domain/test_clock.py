"""Clock port and fixed/system clock behaviour (T2)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from clinic_email_agent.domain.clock import (
    DEMO_NOW,
    Clock,
    FixedClock,
    SystemClock,
)

GUAYAQUIL = ZoneInfo("America/Guayaquil")


def test_demo_now_is_tuesday_1_december_2026_at_nine() -> None:
    assert datetime(2026, 12, 1, 9, 0, tzinfo=GUAYAQUIL) == DEMO_NOW
    assert DEMO_NOW.tzinfo is GUAYAQUIL
    assert DEMO_NOW.weekday() == 1


def test_fixed_clock_returns_the_configured_instant() -> None:
    clock: Clock = FixedClock(DEMO_NOW)

    assert clock.now() == DEMO_NOW


def test_fixed_clock_rejects_naive_datetimes() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        FixedClock(datetime(2026, 12, 1, 9, 0))  # noqa: DTZ001 - intentionally naive


def test_fixed_clock_normalises_to_clinic_timezone() -> None:
    utc_instant = datetime(2026, 12, 1, 14, 0, tzinfo=ZoneInfo("UTC"))
    clock = FixedClock(utc_instant)

    assert clock.now() == DEMO_NOW
    assert clock.now().tzinfo is GUAYAQUIL


def test_fixed_clock_advance_accepts_minutes_hours_and_days() -> None:
    clock = FixedClock(DEMO_NOW)

    clock.advance(minutes=30)
    assert clock.now() == DEMO_NOW + timedelta(minutes=30)

    clock.advance(hours=2)
    assert clock.now() == DEMO_NOW + timedelta(hours=2, minutes=30)

    clock.advance(days=1)
    assert clock.now() == DEMO_NOW + timedelta(days=1, hours=2, minutes=30)


def test_fixed_clock_advance_without_delta_keeps_instant() -> None:
    clock = FixedClock(DEMO_NOW)

    clock.advance()

    assert clock.now() == DEMO_NOW


def test_system_clock_is_aware_and_in_clinic_timezone() -> None:
    now = SystemClock().now()

    assert now.tzinfo is not None
    assert now.utcoffset() == timedelta(hours=-5)
    assert now.tzinfo == GUAYAQUIL
