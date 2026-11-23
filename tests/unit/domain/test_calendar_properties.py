"""Property tests for the business calendar (D32 acceptance)."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from hypothesis import given
from hypothesis import strategies as st

from clinic_email_agent.domain.calendar import BusinessCalendar, business_minutes_between

GUAYAQUIL = ZoneInfo("America/Guayaquil")
START = datetime(2026, 1, 1, tzinfo=GUAYAQUIL)
END = datetime(2027, 12, 31, 23, 59, tzinfo=GUAYAQUIL)


def clinic_datetimes() -> st.SearchStrategy[datetime]:
    return st.datetimes(
        min_value=START,
        max_value=END,
        timezones=st.just(GUAYAQUIL),
    )


def closing_instants(calendar: BusinessCalendar, value: datetime) -> list[datetime]:
    closing: list[datetime] = []
    current = value.date() - timedelta(days=1)
    for _ in range(10):
        start, end = calendar.hours.get(current.weekday(), (None, None))
        if start is not None and end is not None:
            closing.append(datetime.combine(current, end, tzinfo=GUAYAQUIL))
        current += timedelta(days=1)
    return closing


@given(start=clinic_datetimes(), minutes=st.integers(min_value=1, max_value=3000))
def test_add_business_minutes_stays_in_open_time_or_at_closing(
    start: datetime, minutes: int
) -> None:
    calendar = BusinessCalendar.from_holidays(())

    result = calendar.add_business_minutes(start, minutes)

    assert result >= start
    assert calendar.is_open(result) or result in closing_instants(calendar, result)


@given(start=clinic_datetimes(), minutes=st.integers(min_value=1, max_value=3000))
def test_business_minutes_between_is_the_requested_budget(start: datetime, minutes: int) -> None:
    calendar = BusinessCalendar.from_holidays(())

    result = calendar.add_business_minutes(start, minutes)

    assert business_minutes_between(start, result, calendar) == minutes


@given(
    start=clinic_datetimes(),
    before=st.integers(min_value=0, max_value=1500),
    extra=st.integers(min_value=0, max_value=1500),
)
def test_add_business_minutes_is_monotonic(start: datetime, before: int, extra: int) -> None:
    calendar = BusinessCalendar.from_holidays(())

    earlier = calendar.add_business_minutes(start, before)
    later = calendar.add_business_minutes(start, before + extra)

    assert later >= earlier


@given(start=clinic_datetimes(), minutes=st.integers(min_value=1, max_value=3000))
def test_result_never_lands_on_a_holiday_or_sunday(start: datetime, minutes: int) -> None:
    calendar = BusinessCalendar.from_holidays((datetime(2026, 12, 25, tzinfo=GUAYAQUIL).date(),))

    result = calendar.add_business_minutes(start, minutes)
    closing = datetime.combine(result.date(), time(19, 0), tzinfo=GUAYAQUIL)

    if result < closing:
        assert result.weekday() != 6
        assert result.date() != datetime(2026, 12, 25, tzinfo=GUAYAQUIL).date()
