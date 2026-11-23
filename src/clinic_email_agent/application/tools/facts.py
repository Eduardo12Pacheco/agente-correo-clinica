"""Bundled clinic facts and holiday data for the tool implementations (S62)."""

from __future__ import annotations

import json
from datetime import date, time
from importlib import resources
from typing import Any

from clinic_email_agent.domain.calendar import BusinessCalendar
from clinic_email_agent.domain.clock import CLINIC_TZ

_WEEKDAYS = {
    "mon": 0,
    "tue": 1,
    "wed": 2,
    "thu": 3,
    "fri": 4,
    "sat": 5,
    "sun": 6,
}


def load_clinic_facts() -> dict[str, Any]:
    """Read the bundled ``clinic_facts.json`` (authoritative business facts)."""
    resource = resources.files("clinic_email_agent.sample_data").joinpath("clinic_facts.json")
    payload: dict[str, Any] = json.loads(resource.read_text(encoding="utf-8"))
    return payload


def load_holidays() -> frozenset[date]:
    """Read the bundled nominal Ecuadorian holidays."""
    resource = resources.files("clinic_email_agent.sample_data").joinpath("holidays.json")
    payload: dict[str, Any] = json.loads(resource.read_text(encoding="utf-8"))
    return frozenset(date.fromisoformat(value) for value in payload["dates"])


def opening_hours(facts: dict[str, Any]) -> dict[int, tuple[time, time]]:
    """Map the JSON hours blocks to ``weekday -> (open, close)``."""
    hours: dict[int, tuple[time, time]] = {}
    for block in facts.get("hours", {}).values():
        opens = block.get("open")
        closes = block.get("close")
        if not opens or not closes:
            continue
        for name in block.get("days", []):
            weekday = _WEEKDAYS.get(str(name).lower())
            if weekday is None:
                continue
            hours[weekday] = (time.fromisoformat(opens), time.fromisoformat(closes))
    return hours


def calendar_from_facts(
    facts: dict[str, Any], holidays: frozenset[date] | None = None
) -> BusinessCalendar:
    """Build the business calendar from the bundled facts."""
    return BusinessCalendar(
        hours=opening_hours(facts),
        holidays=holidays or frozenset(),
        tz=CLINIC_TZ,
    )


__all__ = [
    "calendar_from_facts",
    "load_clinic_facts",
    "load_holidays",
    "opening_hours",
]
