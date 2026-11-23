"""Business calendar, holidays and SLA states (D32, T2)."""

import json
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from clinic_email_agent.domain.calendar import (
    BusinessCalendar,
    business_minutes_between,
    sla_state,
    sla_state_wallclock,
)
from clinic_email_agent.domain.enums import SlaState

GUAYAQUIL = ZoneInfo("America/Guayaquil")
SAMPLE_DATA = (
    Path(__file__).resolve().parents[3]
    / "src"
    / "clinic_email_agent"
    / "sample_data"
    / "holidays.json"
)


def at(year: int, month: int, day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=GUAYAQUIL)


@pytest.fixture(scope="module")
def calendar() -> BusinessCalendar:
    payload = json.loads(SAMPLE_DATA.read_text(encoding="utf-8"))
    assert payload["nominal"] is True
    return BusinessCalendar.from_holidays(date.fromisoformat(item) for item in payload["dates"])


def test_holidays_json_has_the_nominal_dates_of_d32() -> None:
    payload = json.loads(SAMPLE_DATA.read_text(encoding="utf-8"))
    dates = [date.fromisoformat(item) for item in payload["dates"]]

    assert dates == sorted(dates)
    assert date(2026, 12, 25) in dates
    assert date(2027, 3, 26) in dates
    assert len(dates) == 22


def test_is_open_respects_hours_and_closing_instants(calendar: BusinessCalendar) -> None:
    assert calendar.is_open(at(2026, 12, 1, 8, 0)) is True
    assert calendar.is_open(at(2026, 12, 1, 18, 59)) is True
    assert calendar.is_open(at(2026, 12, 1, 19, 0)) is False
    assert calendar.is_open(at(2026, 12, 1, 7, 59)) is False
    assert calendar.is_open(at(2026, 12, 5, 12, 59)) is True
    assert calendar.is_open(at(2026, 12, 5, 13, 0)) is False
    assert calendar.is_open(at(2026, 12, 6, 10, 0)) is False


def test_holiday_is_closed(calendar: BusinessCalendar) -> None:
    assert calendar.is_open(at(2026, 12, 25, 10, 0)) is False
    assert calendar.next_open(at(2026, 12, 25, 10, 0)) == at(2026, 12, 26, 8, 0)


def test_next_open_handles_before_open_after_close_and_weekend(
    calendar: BusinessCalendar,
) -> None:
    assert calendar.next_open(at(2026, 12, 1, 7, 0)) == at(2026, 12, 1, 8, 0)
    assert calendar.next_open(at(2026, 12, 1, 19, 15)) == at(2026, 12, 2, 8, 0)
    assert calendar.next_open(at(2026, 12, 4, 19, 0)) == at(2026, 12, 5, 8, 0)
    assert calendar.next_open(at(2026, 12, 5, 13, 30)) == at(2026, 12, 7, 8, 0)
    assert calendar.next_open(at(2026, 12, 1, 10, 0)) == at(2026, 12, 1, 10, 0)


def test_received_tuesday_18_00_due_wednesday_09_00(calendar: BusinessCalendar) -> None:
    due = calendar.add_business_minutes(at(2026, 12, 1, 18, 0), 120)

    assert due == at(2026, 12, 2, 9, 0)


def test_saturday_12_30_due_monday_09_30(calendar: BusinessCalendar) -> None:
    due = calendar.add_business_minutes(at(2026, 12, 5, 12, 30), 120)

    assert due == at(2026, 12, 7, 9, 30)


def test_sunday_10_00_due_monday_10_00(calendar: BusinessCalendar) -> None:
    due = calendar.add_business_minutes(at(2026, 12, 6, 10, 0), 120)

    assert due == at(2026, 12, 7, 10, 0)


def test_wednesday_23_december_18_30_due_24_december_09_30(
    calendar: BusinessCalendar,
) -> None:
    due = calendar.add_business_minutes(at(2026, 12, 23, 18, 30), 120)

    assert due == at(2026, 12, 24, 9, 30)


def test_add_business_minutes_returns_closing_instant_for_last_minute(
    calendar: BusinessCalendar,
) -> None:
    assert calendar.add_business_minutes(at(2026, 12, 1, 18, 0), 60) == at(2026, 12, 1, 19, 0)
    assert calendar.add_business_minutes(at(2026, 12, 5, 12, 30), 30) == at(2026, 12, 5, 13, 0)


def test_add_zero_minutes_starts_at_next_opening_when_closed(
    calendar: BusinessCalendar,
) -> None:
    assert calendar.add_business_minutes(at(2026, 12, 1, 10, 0), 0) == at(2026, 12, 1, 10, 0)
    assert calendar.add_business_minutes(at(2026, 12, 5, 14, 0), 0) == at(2026, 12, 7, 8, 0)


def test_add_business_minutes_rejects_negative_budget(calendar: BusinessCalendar) -> None:
    with pytest.raises(ValueError, match="negative"):
        calendar.add_business_minutes(at(2026, 12, 1, 10, 0), -1)


def test_business_minutes_between_counts_only_open_time(calendar: BusinessCalendar) -> None:
    assert business_minutes_between(at(2026, 12, 1, 8, 0), at(2026, 12, 1, 19, 0), calendar) == 660
    assert business_minutes_between(at(2026, 12, 1, 18, 0), at(2026, 12, 1, 20, 0), calendar) == 60
    assert business_minutes_between(at(2026, 12, 4, 18, 0), at(2026, 12, 7, 9, 0), calendar) == 420
    assert business_minutes_between(at(2026, 12, 2, 9, 0), at(2026, 12, 1, 9, 0), calendar) == 0


def test_business_calendar_accepts_custom_hours() -> None:
    custom = BusinessCalendar(hours={0: (time(9, 0), time(10, 0))})

    assert custom.is_open(at(2026, 11, 30, 9, 30)) is True
    assert custom.is_open(at(2026, 11, 30, 10, 0)) is False
    assert custom.is_open(at(2026, 12, 1, 9, 30)) is False


def test_naive_datetimes_are_rejected(calendar: BusinessCalendar) -> None:
    naive = datetime(2026, 12, 1, 9, 0)  # noqa: DTZ001 - the rejection is the assertion

    with pytest.raises(ValueError, match="timezone-aware"):
        calendar.is_open(naive)
    with pytest.raises(ValueError, match="timezone-aware"):
        calendar.next_open(naive)
    with pytest.raises(ValueError, match="timezone-aware"):
        calendar.add_business_minutes(naive, 10)


def test_sla_state_uses_remaining_share_of_the_budget(calendar: BusinessCalendar) -> None:
    received = at(2026, 12, 1, 10, 0)
    due = at(2026, 12, 1, 12, 0)

    assert sla_state(at(2026, 12, 1, 11, 0), received, due, calendar, 120) is SlaState.ON_TIME
    assert sla_state(at(2026, 12, 1, 11, 30), received, due, calendar, 120) is SlaState.AT_RISK
    assert sla_state(at(2026, 12, 1, 12, 0), received, due, calendar, 120) is SlaState.BREACHED
    assert sla_state(at(2026, 12, 1, 13, 0), received, due, calendar, 120) is SlaState.BREACHED


def test_sla_state_handles_clinic_close(calendar: BusinessCalendar) -> None:
    received = at(2026, 12, 1, 18, 0)
    due = at(2026, 12, 2, 9, 0)

    assert sla_state(at(2026, 12, 2, 8, 0), received, due, calendar, 120) is SlaState.ON_TIME
    assert sla_state(at(2026, 12, 2, 8, 45), received, due, calendar, 120) is SlaState.AT_RISK


def test_wallclock_sla_state_for_emergencies() -> None:
    due = at(2026, 12, 1, 9, 15)

    assert sla_state_wallclock(at(2026, 12, 1, 9, 5), due, 15) is SlaState.ON_TIME
    assert sla_state_wallclock(at(2026, 12, 1, 9, 12), due, 15) is SlaState.AT_RISK
    assert sla_state_wallclock(at(2026, 12, 1, 9, 15), due, 15) is SlaState.BREACHED


def test_calendar_weekday_hours_are_the_business_facts(calendar: BusinessCalendar) -> None:
    assert calendar.hours[0] == (time(8, 0), time(19, 0))
    assert calendar.hours[5] == (time(8, 0), time(13, 0))
    assert 6 not in calendar.hours


def test_next_open_is_bounded_within_a_year(calendar: BusinessCalendar) -> None:
    only_holiday = BusinessCalendar(
        holidays=frozenset(date(2026, 12, 1) + timedelta(days=offset) for offset in range(400))
    )

    with pytest.raises(ValueError, match="no opening"):
        only_holiday.next_open(at(2026, 12, 1, 9, 0))


def test_calendar_rejects_invalid_schedules() -> None:
    with pytest.raises(ValueError, match="invalid weekday"):
        BusinessCalendar(hours={9: (time(8, 0), time(9, 0))})
    with pytest.raises(ValueError, match="end after it starts"):
        BusinessCalendar(hours={0: (time(10, 0), time(10, 0))})


def test_sla_due_uses_business_minutes(calendar: BusinessCalendar) -> None:
    assert calendar.sla_due(at(2026, 12, 1, 18, 0), 120) == at(2026, 12, 2, 9, 0)


def test_sla_helpers_reject_non_positive_budgets(calendar: BusinessCalendar) -> None:
    with pytest.raises(ValueError, match="positive"):
        sla_state(at(2026, 12, 1, 9, 0), at(2026, 12, 1, 9, 0), at(2026, 12, 1, 11, 0), calendar, 0)
    with pytest.raises(ValueError, match="positive"):
        sla_state_wallclock(at(2026, 12, 1, 9, 0), at(2026, 12, 1, 9, 15), -1)


def test_sla_state_before_receipt_is_on_time(calendar: BusinessCalendar) -> None:
    assert (
        sla_state(
            at(2026, 12, 1, 8, 0),
            at(2026, 12, 1, 9, 0),
            at(2026, 12, 1, 11, 0),
            calendar,
            120,
        )
        is SlaState.ON_TIME
    )
