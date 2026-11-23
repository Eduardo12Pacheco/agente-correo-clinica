"""Pure appointment slot generator over clinic opening hours (T8, S61).

Slots are candidate starts on a 15-minute grid.  The generator returns a set of
mutually non-overlapping slots, honouring practitioner weekdays, branch
compatibility, holidays and already busy intervals.  Keeping the selection
non-overlapping makes the output directly usable as a booking plan and gives
the T8 property test a strong invariant.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from clinic_email_agent.domain.calendar import BusinessCalendar
from clinic_email_agent.domain.clock import ensure_aware

_GRID_MINUTES = 15
_MINUTES_PER_DAY = 24 * 60
_VALID_WEEKDAYS = frozenset(range(7))


@dataclass(frozen=True)
class PractitionerRules:
    """Availability of one practitioner: branches and weekly working days."""

    practitioner_id: str
    branches: tuple[str, ...]
    weekdays: frozenset[int]

    def __post_init__(self) -> None:
        if not self.practitioner_id:
            raise ValueError("practitioner_id is required")
        if not self.branches:
            raise ValueError("at least one branch is required")
        if not self.weekdays:
            raise ValueError("at least one weekday is required")
        for weekday in self.weekdays:
            if weekday not in _VALID_WEEKDAYS:
                raise ValueError(f"invalid weekday: {weekday}")


@dataclass(frozen=True)
class Interval:
    """Half-open occupied interval ``[start, end)``."""

    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        start = ensure_aware(self.start)
        end = ensure_aware(self.end)
        if end <= start:
            raise ValueError("interval must end after it starts")
        object.__setattr__(self, "start", start)
        object.__setattr__(self, "end", end)


@dataclass(frozen=True)
class Slot:
    """A free appointment slot for one practitioner and branch."""

    start: datetime
    end: datetime
    practitioner_id: str
    branch: str

    def __post_init__(self) -> None:
        start = ensure_aware(self.start)
        end = ensure_aware(self.end)
        if end <= start:
            raise ValueError("slot must end after it starts")
        object.__setattr__(self, "start", start)
        object.__setattr__(self, "end", end)


def _overlaps(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    return a_start < b_end and b_start < a_end


def is_slot_free(slot: Slot, busy: Iterable[Interval]) -> bool:
    """Return whether ``slot`` does not overlap any busy interval."""
    return all(
        not _overlaps(slot.start, slot.end, interval.start, interval.end) for interval in busy
    )


def _day_candidates(
    rules: PractitionerRules,
    service_minutes: int,
    day: date,
    calendar: BusinessCalendar,
) -> list[Slot]:
    if day in calendar.holidays or day.weekday() not in rules.weekdays:
        return []
    hours = calendar.hours.get(day.weekday())
    if hours is None:
        return []
    opens, closes = hours
    starts: list[Slot] = []
    for branch in rules.branches:
        current = datetime.combine(day, opens, tzinfo=calendar.tz)
        closing = datetime.combine(day, closes, tzinfo=calendar.tz)
        while current + timedelta(minutes=service_minutes) <= closing:
            starts.append(
                Slot(
                    start=current,
                    end=current + timedelta(minutes=service_minutes),
                    practitioner_id=rules.practitioner_id,
                    branch=branch,
                )
            )
            current += timedelta(minutes=_GRID_MINUTES)
    return starts


def generate_slots(  # noqa: PLR0913, PLR0917 - plan signature
    rules: PractitionerRules,
    service_minutes: int,
    start_date: date,
    end_date: date,
    busy: Sequence[Interval],
    calendar: BusinessCalendar,
) -> list[Slot]:
    """Generate mutually non-overlapping free slots in ``[start_date, end_date]``.

    The result is sorted by start instant; when two branches offer the same
    start, the branch name breaks the tie deterministically.
    """
    if service_minutes <= 0:
        raise ValueError("service_minutes must be positive")
    if end_date < start_date:
        raise ValueError("end_date cannot be before start_date")
    if service_minutes > _MINUTES_PER_DAY:
        return []

    normalised_busy = list(busy)
    for interval in normalised_busy:
        ensure_aware(interval.start)
        ensure_aware(interval.end)

    selected: list[Slot] = []
    day = start_date
    while day <= end_date:
        for candidate in sorted(
            _day_candidates(rules, service_minutes, day, calendar),
            key=lambda slot: (slot.start, slot.branch),
        ):
            if not is_slot_free(candidate, normalised_busy):
                continue
            if any(
                _overlaps(candidate.start, candidate.end, slot.start, slot.end) for slot in selected
            ):
                continue
            selected.append(candidate)
        day += timedelta(days=1)
    return selected


__all__ = [
    "Interval",
    "PractitionerRules",
    "Slot",
    "generate_slots",
    "is_slot_free",
]
