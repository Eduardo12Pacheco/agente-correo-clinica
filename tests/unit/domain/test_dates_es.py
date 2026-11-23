"""Spanish date and time parsing for the email channel (S25, T5)."""

from __future__ import annotations

from datetime import date, time

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clinic_email_agent.domain.clock import DEMO_NOW
from clinic_email_agent.domain.dates_es import (
    DateKind,
    parse_birth_dates,
    parse_dates_es,
    parse_times_es,
)

TODAY = DEMO_NOW.date()


@pytest.mark.parametrize(
    ("text", "expected_date", "expected_time"),
    [
        ("hoy", date(2026, 12, 1), None),
        ("Hoy a las 4 de la tarde", date(2026, 12, 1), time(16, 0)),
        ("mañana", date(2026, 12, 2), None),
        ("mañana a las 10", date(2026, 12, 2), time(10, 0)),
        ("pasado mañana", date(2026, 12, 3), None),
        ("el lunes", date(2026, 12, 7), None),
        ("este jueves", date(2026, 12, 3), None),
        ("el jueves a las 3 de la tarde", date(2026, 12, 3), time(15, 0)),
        ("el próximo lunes", date(2026, 12, 7), None),
        ("el proximo viernes", date(2026, 12, 4), None),
        ("el martes", date(2026, 12, 8), None),
        ("el próximo martes de la semana", date(2026, 12, 8), None),
        ("el sábado a las 9", date(2026, 12, 5), time(9, 0)),
        ("el domingo", date(2026, 12, 6), None),
        ("el 5 de diciembre", date(2026, 12, 5), None),
        ("el 5 de diciembre de 2026", date(2026, 12, 5), None),
        ("5 de diciembre a las 10:30", date(2026, 12, 5), time(10, 30)),
        ("3 de enero", date(2027, 1, 3), None),
        ("5 dic", date(2026, 12, 5), None),
        ("5 dic a las 8 de la mañana", date(2026, 12, 5), time(8, 0)),
        ("05/12/2026", date(2026, 12, 5), None),
        ("05-12-2026", date(2026, 12, 5), None),
        ("5/12", date(2026, 12, 5), None),
        ("5/12 a las 10h30", date(2026, 12, 5), time(10, 30)),
        ("2026-12-05", date(2026, 12, 5), None),
        ("2026-12-05 a mediodía", date(2026, 12, 5), time(12, 0)),
        ("1 de mayo de 2027", date(2027, 5, 1), None),
        ("31 de diciembre de 2026 a las 12", date(2026, 12, 31), time(12, 0)),
        ("el 24 de diciembre a las 11 am", date(2026, 12, 24), time(11, 0)),
        ("el 24 de diciembre a las 3 pm", date(2026, 12, 24), time(15, 0)),
        ("el 2 de febrero a las 8 de la noche", date(2027, 2, 2), time(20, 0)),
        ("el 2 de febrero a las 1 de la tarde", date(2027, 2, 2), time(13, 0)),
    ],
)
def test_parse_dates_table(text: str, expected_date: date, expected_time: time | None) -> None:
    parsed = parse_dates_es(text, DEMO_NOW)
    assert parsed, f"no date parsed from {text!r}"
    first = parsed[0]
    assert first.date == expected_date
    assert first.time == expected_time


@pytest.mark.parametrize("text", ["31 de febrero", "31/02/2026", "2026-02-30", "nada que ver"])
def test_invalid_or_absent_dates_are_skipped(text: str) -> None:
    assert parse_dates_es(text, DEMO_NOW) == []


def test_span_points_back_to_the_source_text() -> None:
    text = "Quisiera una cita el 5 de diciembre a las 10:30"
    parsed = parse_dates_es(text, DEMO_NOW)
    assert len(parsed) == 1
    span = parsed[0].span
    snippet = text[span[0] : span[1]]
    assert "5 de diciembre" in snippet


def test_kind_classification() -> None:
    assert parse_dates_es("mañana", DEMO_NOW)[0].kind is DateKind.RELATIVE
    assert parse_dates_es("el lunes", DEMO_NOW)[0].kind is DateKind.WEEKDAY
    assert parse_dates_es("5 de diciembre", DEMO_NOW)[0].kind is DateKind.WRITTEN
    assert parse_dates_es("5/12", DEMO_NOW)[0].kind is DateKind.NUMERIC
    assert parse_dates_es("2026-12-05", DEMO_NOW)[0].kind is DateKind.ISO


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a las 10", [time(10, 0)]),
        ("a las 3", [time(15, 0)]),
        ("a las 8", [time(8, 0)]),
        ("a las 12", [time(12, 0)]),
        ("10:30", [time(10, 30)]),
        ("10h30", [time(10, 30)]),
        ("10 am", [time(10, 0)]),
        ("10 pm", [time(22, 0)]),
        ("a las 3 de la tarde", [time(15, 0)]),
        ("8 de la noche", [time(20, 0)]),
        ("8 de la mañana", [time(8, 0)]),
        ("mediodía", [time(12, 0)]),
        ("no tengo hora", []),
    ],
)
def test_parse_times_table(text: str, expected: list[time]) -> None:
    assert [item.time for item in parse_times_es(text)] == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("15/03/1990", [date(1990, 3, 15)]),
        ("15-03-1990", [date(1990, 3, 15)]),
        ("1990-03-15", [date(1990, 3, 15)]),
        ("15 de marzo de 1990", [date(1990, 3, 15)]),
        ("15 marzo 1990", [date(1990, 3, 15)]),
        ("Nací el 15 de marzo de 1990.", [date(1990, 3, 15)]),
        ("15/03/2050", []),
        ("15/03/1899", []),
        ("31/02/1990", []),
        ("31 de febrero de 1990", []),
        ("sin fecha", []),
    ],
)
def test_parse_birth_dates_table(text: str, expected: list[date]) -> None:
    assert parse_birth_dates(text, TODAY) == expected


def test_parse_birth_dates_deduplicates() -> None:
    assert parse_birth_dates("15/03/1990 o 15 de marzo de 1990", TODAY) == [date(1990, 3, 15)]


def test_date_after_time_is_still_associated() -> None:
    parsed = parse_dates_es("a las 10:30 del 5 de diciembre", DEMO_NOW)
    assert len(parsed) == 1
    assert parsed[0].date == date(2026, 12, 5)
    assert parsed[0].time == time(10, 30)


@given(st.text(max_size=250))
def test_parsers_never_raise(text: str) -> None:
    parse_dates_es(text, DEMO_NOW)
    parse_times_es(text)
    parse_birth_dates(text, TODAY)


_RELATIVE_EXPRESSIONS = st.sampled_from(
    [
        "hoy",
        "mañana",
        "pasado mañana",
        "el lunes",
        "el próximo lunes",
        "este viernes",
        "mañana a las 10",
        "el jueves a las 3 de la tarde",
    ]
)


@given(_RELATIVE_EXPRESSIONS)
def test_relative_expressions_are_never_in_the_past(text: str) -> None:
    for parsed in parse_dates_es(text, DEMO_NOW):
        assert parsed.date >= TODAY
