"""Schedule slot generator over practitioner rules and the clinic calendar (T8, S61)."""

from __future__ import annotations

import itertools
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clinic_email_agent.domain.calendar import BusinessCalendar
from clinic_email_agent.domain.schedule import (
    Interval,
    PractitionerRules,
    Slot,
    generate_slots,
    is_slot_free,
)

TZ = ZoneInfo("America/Guayaquil")


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=TZ)


def weekday_rules(days: tuple[int, ...] = (0, 1, 2, 3, 4)) -> PractitionerRules:
    return PractitionerRules(
        practitioner_id="D01",
        branches=("URD",),
        weekdays=frozenset(days),
    )


@pytest.fixture(scope="module")
def calendar() -> BusinessCalendar:
    return BusinessCalendar.from_holidays([date(2026, 12, 25)])


def test_generated_slots_are_on_the_grid_inside_opening_hours(
    calendar: BusinessCalendar,
) -> None:
    slots = generate_slots(
        weekday_rules(),
        service_minutes=45,
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 1),
        busy=[],
        calendar=calendar,
    )

    assert slots
    assert all(slot.start.minute % 15 == 0 for slot in slots)
    assert all(slot.start.second == 0 for slot in slots)
    assert all(slot.start >= at(1, 8) for slot in slots)
    assert all(slot.end <= at(1, 19) for slot in slots)
    assert all(slot.branch == "URD" for slot in slots)


def test_generated_slots_do_not_overlap_each_other(calendar: BusinessCalendar) -> None:
    slots = generate_slots(
        weekday_rules(),
        service_minutes=60,
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 4),
        busy=[],
        calendar=calendar,
    )

    for previous, current in itertools.pairwise(slots):
        assert previous.end <= current.start


def test_busy_intervals_are_excluded(calendar: BusinessCalendar) -> None:
    busy = [Interval(start=at(1, 8), end=at(1, 10))]

    slots = generate_slots(
        weekday_rules(),
        service_minutes=30,
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 1),
        busy=busy,
        calendar=calendar,
    )

    assert slots
    assert all(slot.start >= at(1, 10) for slot in slots)


def test_weekends_holidays_and_non_working_days_have_no_slots(
    calendar: BusinessCalendar,
) -> None:
    assert (
        generate_slots(
            weekday_rules((6,)),
            service_minutes=30,
            start_date=date(2026, 12, 6),
            end_date=date(2026, 12, 6),
            busy=[],
            calendar=calendar,
        )
        == []
    )
    assert (
        generate_slots(
            weekday_rules(),
            service_minutes=30,
            start_date=date(2026, 12, 25),
            end_date=date(2026, 12, 25),
            busy=[],
            calendar=calendar,
        )
        == []
    )
    assert (
        generate_slots(
            weekday_rules((5,)),
            service_minutes=30,
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 1),
            busy=[],
            calendar=calendar,
        )
        == []
    )


def test_saturday_uses_the_short_opening_interval(calendar: BusinessCalendar) -> None:
    slots = generate_slots(
        weekday_rules((5,)),
        service_minutes=45,
        start_date=date(2026, 12, 5),
        end_date=date(2026, 12, 5),
        busy=[],
        calendar=calendar,
    )

    assert slots
    assert slots[0].start == at(5, 8)
    assert slots[-1].end <= at(5, 13)


def test_each_configured_branch_can_generate_slots(calendar: BusinessCalendar) -> None:
    for branch in ("URD", "SAM"):
        rules = PractitionerRules(
            practitioner_id="D02", branches=(branch,), weekdays=frozenset({2})
        )

        slots = generate_slots(
            rules,
            service_minutes=30,
            start_date=date(2026, 12, 2),
            end_date=date(2026, 12, 2),
            busy=[],
            calendar=calendar,
        )

        assert slots
        assert {slot.branch for slot in slots} == {branch}


def test_is_slot_free_checks_overlap() -> None:
    slot = Slot(start=at(1, 10), end=at(1, 11), practitioner_id="D01", branch="URD")

    assert is_slot_free(slot, [Interval(start=at(1, 9), end=at(1, 10))]) is True
    assert is_slot_free(slot, [Interval(start=at(1, 10, 30), end=at(1, 10, 45))]) is False


@pytest.mark.parametrize("minutes", [0, -15])
def test_invalid_service_durations_are_rejected(calendar: BusinessCalendar, minutes: int) -> None:
    with pytest.raises(ValueError, match="service_minutes"):
        generate_slots(
            weekday_rules(),
            service_minutes=minutes,
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 1),
            busy=[],
            calendar=calendar,
        )


def test_naive_busy_intervals_are_rejected(calendar: BusinessCalendar) -> None:
    with pytest.raises(ValueError, match="timezone"):
        generate_slots(
            weekday_rules(),
            service_minutes=30,
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 1),
            busy=[
                Interval(
                    start=datetime(2026, 12, 1, 8),  # noqa: DTZ001 - intentional naive case
                    end=datetime(2026, 12, 1, 9),  # noqa: DTZ001 - intentional naive case
                )
            ],
            calendar=calendar,
        )


def _assert_slot_invariants(
    slots: list[Slot],
    busy: list[Interval],
    calendar: BusinessCalendar,
    rules: PractitionerRules,
    service_minutes: int,
) -> None:
    for slot in slots:
        assert slot.practitioner_id == rules.practitioner_id
        assert slot.branch in rules.branches
        assert slot.start.minute % 15 == 0
        assert slot.end - slot.start == timedelta(minutes=service_minutes)
        assert slot.start.date() == slot.end.date()
        assert slot.start.date() not in calendar.holidays
        assert slot.start.weekday() in rules.weekdays
        hours = calendar.hours[slot.start.weekday()]
        assert slot.start >= datetime.combine(slot.start.date(), hours[0], tzinfo=TZ)
        assert slot.end <= datetime.combine(slot.start.date(), hours[1], tzinfo=TZ)
        assert is_slot_free(slot, busy)

    for previous, current in itertools.pairwise(slots):
        assert previous.end <= current.start


@given(
    days=st.lists(st.integers(min_value=0, max_value=6), min_size=1, max_size=4, unique=True),
    minutes=st.integers(min_value=15, max_value=120),
    day_offset=st.integers(min_value=0, max_value=120),
)
def test_schedule_properties(days: list[int], minutes: int, day_offset: int) -> None:
    calendar = BusinessCalendar.from_holidays([date(2026, 12, 25), date(2027, 1, 1)])
    start_day = date(2026, 11, 15) + timedelta(days=day_offset)
    end_day = start_day + timedelta(days=6)
    rules = PractitionerRules(
        practitioner_id="D99",
        branches=("URD",),
        weekdays=frozenset(days),
    )
    busy = [
        Interval(
            start=datetime.combine(start_day, time(10, 0), tzinfo=TZ),
            end=datetime.combine(start_day, time(10, 45), tzinfo=TZ),
        )
    ]

    slots = generate_slots(
        rules,
        service_minutes=minutes,
        start_date=start_day,
        end_date=end_day,
        busy=busy,
        calendar=calendar,
    )

    _assert_slot_invariants(slots, busy, calendar, rules, minutes)
