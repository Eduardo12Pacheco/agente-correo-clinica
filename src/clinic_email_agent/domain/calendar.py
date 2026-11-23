"""Business hours, holidays and SLA deadlines in the clinic timezone (D32)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from types import MappingProxyType
from zoneinfo import ZoneInfo

from clinic_email_agent.domain.clock import CLINIC_TZ, ensure_aware
from clinic_email_agent.domain.enums import SlaState

DEFAULT_HOURS: Mapping[int, tuple[time, time]] = MappingProxyType(
    {
        0: (time(8, 0), time(19, 0)),
        1: (time(8, 0), time(19, 0)),
        2: (time(8, 0), time(19, 0)),
        3: (time(8, 0), time(19, 0)),
        4: (time(8, 0), time(19, 0)),
        5: (time(8, 0), time(13, 0)),
    }
)

# One year plus a day keeps next_open bounded; the bundled holidays cover 2026-2027 only.
_MAX_SEARCH_DAYS = 367
_VALID_WEEKDAYS = frozenset(range(7))


@dataclass(frozen=True)
class BusinessCalendar:
    """Opening hours and holidays used by SLA and slot arithmetic."""

    hours: Mapping[int, tuple[time, time]] = field(default_factory=lambda: dict(DEFAULT_HOURS))
    holidays: frozenset[date] = frozenset()
    tz: ZoneInfo = CLINIC_TZ

    def __post_init__(self) -> None:
        normalised: dict[int, tuple[time, time]] = {}
        for weekday, interval in self.hours.items():
            if weekday not in _VALID_WEEKDAYS:
                raise ValueError(f"invalid weekday: {weekday}")
            opens, closes = interval
            if opens >= closes:
                raise ValueError(f"opening interval must end after it starts: {interval}")
            normalised[weekday] = (opens, closes)
        object.__setattr__(self, "hours", MappingProxyType(normalised))
        object.__setattr__(self, "holidays", frozenset(self.holidays))

    @classmethod
    def from_holidays(
        cls,
        dates: Iterable[date],
        *,
        hours: Mapping[int, tuple[time, time]] | None = None,
        tz: ZoneInfo = CLINIC_TZ,
    ) -> BusinessCalendar:
        return cls(
            hours=dict(hours) if hours is not None else dict(DEFAULT_HOURS),
            holidays=frozenset(dates),
            tz=tz,
        )

    def _local(self, value: datetime) -> datetime:
        return ensure_aware(value).astimezone(self.tz)

    def _interval(self, day: date) -> tuple[datetime, datetime] | None:
        if day in self.holidays:
            return None
        rule = self.hours.get(day.weekday())
        if rule is None:
            return None
        opens, closes = rule
        return (
            datetime.combine(day, opens, tzinfo=self.tz),
            datetime.combine(day, closes, tzinfo=self.tz),
        )

    def is_open(self, when: datetime) -> bool:
        local = self._local(when)
        interval = self._interval(local.date())
        if interval is None:
            return False
        opens, closes = interval
        return opens <= local < closes

    def next_open(self, when: datetime) -> datetime:
        """Return ``when`` if open, else the next opening instant."""
        local = self._local(when)
        if self.is_open(local):
            return local
        day = local.date()
        for _ in range(_MAX_SEARCH_DAYS):
            interval = self._interval(day)
            if interval is not None:
                opens, _ = interval
                if opens > local:
                    return opens
            day += timedelta(days=1)
        raise ValueError("no opening found within the search horizon")

    def add_business_minutes(self, start: datetime, minutes: int) -> datetime:
        """Add ``minutes`` of open time, skipping nights, weekends and holidays."""
        if minutes < 0:
            raise ValueError("minutes cannot be negative")
        current = self._local(start)
        if minutes == 0:
            return current if self.is_open(current) else self.next_open(current)

        remaining = timedelta(minutes=minutes)
        current = current if self.is_open(current) else self.next_open(current)
        for _ in range(10_000):
            interval = self._interval(current.date())
            if interval is None:
                current = self.next_open(current)
                continue
            closes = interval[1]
            available = closes - current
            if remaining <= available:
                return current + remaining
            remaining -= available
            current = self.next_open(closes)
        raise ValueError("business-minute addition did not converge")

    def business_minutes_between(self, start: datetime, end: datetime) -> int:
        """Whole open minutes between two instants (0 when ``end <= start``)."""
        first = self._local(start)
        last = self._local(end)
        if last <= first:
            return 0

        total = timedelta()
        day = first.date()
        while day <= last.date():
            interval = self._interval(day)
            if interval is not None:
                opens, closes = interval
                overlap_start = max(opens, first)
                overlap_end = min(closes, last)
                if overlap_end > overlap_start:
                    total += overlap_end - overlap_start
            day += timedelta(days=1)
        return int(total // timedelta(minutes=1))

    def sla_due(self, received_at: datetime, budget_minutes: int) -> datetime:
        """First-response deadline in business minutes."""
        return self.add_business_minutes(received_at, budget_minutes)


def business_minutes_between(
    start: datetime,
    end: datetime,
    calendar: BusinessCalendar,
) -> int:
    """Module-level convenience wrapper around the calendar method."""
    return calendar.business_minutes_between(start, end)


def sla_state(
    now: datetime,
    received_at: datetime,
    due_at: datetime,
    calendar: BusinessCalendar,
    budget_minutes: int,
) -> SlaState:
    """Classify an SLA timer using business time before the deadline."""
    if budget_minutes <= 0:
        raise ValueError("budget_minutes must be positive")
    current = ensure_aware(now)
    due = ensure_aware(due_at)
    received = ensure_aware(received_at)
    if current >= due:
        return SlaState.BREACHED
    remaining = calendar.business_minutes_between(current, due)
    if current < received:
        remaining = max(remaining, budget_minutes)
    if remaining <= budget_minutes * 0.25:
        return SlaState.AT_RISK
    return SlaState.ON_TIME


def sla_state_wallclock(
    now: datetime,
    due_at: datetime,
    budget_minutes: int,
) -> SlaState:
    """Wall-clock SLA classification used by 15-minute emergency timers."""
    if budget_minutes <= 0:
        raise ValueError("budget_minutes must be positive")
    current = ensure_aware(now)
    due = ensure_aware(due_at)
    if current >= due:
        return SlaState.BREACHED
    remaining_seconds = (due - current).total_seconds()
    if remaining_seconds <= budget_minutes * 60 * 0.25:
        return SlaState.AT_RISK
    return SlaState.ON_TIME
