"""Spanish date, time and birth-date parsing for the email channel (S25, T5).

Expressions are resolved against the injected instant (the clinic timezone),
never against the wall clock, so the pipeline stays deterministic. Numeric
dates are always day-first (Ecuador) and a year-less date resolves to its next
occurrence on or after today.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from clinic_email_agent.domain.textfold import fold_text

__all__ = [
    "DateKind",
    "ParsedDate",
    "ParsedTime",
    "parse_birth_dates",
    "parse_dates_es",
    "parse_times_es",
]

_MONTHS: dict[str, int] = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}

_MONTH_ABBREVIATIONS: dict[str, int] = {
    "ene": 1,
    "feb": 2,
    "mar": 3,
    "abr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "ago": 8,
    "sep": 9,
    "set": 9,
    "oct": 10,
    "nov": 11,
    "dic": 12,
}

_WEEKDAYS: dict[str, int] = {
    "lunes": 0,
    "martes": 1,
    "miercoles": 2,
    "jueves": 3,
    "viernes": 4,
    "sabado": 5,
    "domingo": 6,
}

_MONTH_NAMES = "|".join(_MONTHS)
_MONTH_ABBREVIATION_NAMES = "|".join(_MONTH_ABBREVIATIONS)
_WEEKDAY_NAMES = "|".join(_WEEKDAYS)

_RELATIVE_RE = re.compile(r"\b(pasado\s+manana|manana|hoy)\b")
_WEEKDAY_RE = re.compile(rf"\b(?:(este|esta|proximo|proxima)\s+)?({_WEEKDAY_NAMES})\b")
_WRITTEN_DATE_RE = re.compile(
    rf"\b(?:el\s+)?(\d{{1,2}})\s+de\s+({_MONTH_NAMES})(?:\s+(?:de|del)\s+(\d{{4}}))?\b",
)
_SHORT_DATE_RE = re.compile(
    rf"\b(\d{{1,2}})\s+({_MONTH_ABBREVIATION_NAMES})\.?(?:\s+(?:de\s+)?(\d{{4}}))?\b",
)
_ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_NUMERIC_DATE_RE = re.compile(r"(?<![\d-])\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b")

_MIDDAY_RE = re.compile(r"\bmediodia\b")
_CLOCK_RE = re.compile(r"\b(?:a\s+las?\s+)?(\d{1,2})[:h](\d{2})\b")
_AMPM_RE = re.compile(r"\b(?:a\s+las?\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)\b")
_DAYPART_RE = re.compile(r"\b(?:a\s+las?\s+)?(\d{1,2})\s+de\s+la\s+(manana|tarde|noche)\b")
_BARE_HOUR_RE = re.compile(r"\b(?:a\s+las?)\s+(\d{1,2})\b")

_BIRTH_NUMERIC_RE = re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b")
_BIRTH_ISO_RE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_BIRTH_WRITTEN_LONG_RE = re.compile(
    rf"\b(\d{{1,2}})\s+de\s+({_MONTH_NAMES})\s+de\s+(\d{{4}})\b",
)
_BIRTH_WRITTEN_SHORT_RE = re.compile(rf"\b(\d{{1,2}})\s+({_MONTH_NAMES})\s+(\d{{4}})\b")

_MAX_TIME_GAP = 60
_MAX_TIME_BEFORE_GAP = 25
_MIN_BIRTH_YEAR = 1900
_DAYS_IN_WEEK = 7
_LAST_YEAR_OFFSET = 2
_TWO_DIGIT_YEAR_LIMIT = 2
_NOON_HOUR = 12
_BARE_PM_MIN = 1
_BARE_PM_MAX = 7
_NEXT_WEEK_OFFSET = 7


class DateKind(StrEnum):
    """How a date expression was written."""

    RELATIVE = "relative"
    WEEKDAY = "weekday"
    WRITTEN = "written"
    NUMERIC = "numeric"
    ISO = "iso"


class ParsedDate(BaseModel):
    """A date (optionally with a time) plus the span it came from."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    date: dt.date
    time: dt.time | None = None
    kind: DateKind
    span: tuple[int, int]


class ParsedTime(BaseModel):
    """A standalone time expression."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    time: dt.time
    span: tuple[int, int]


@dataclass(frozen=True)
class _DateCandidate:
    start: int
    end: int
    value: dt.date
    kind: DateKind


@dataclass(frozen=True)
class _TimeCandidate:
    start: int
    end: int
    value: dt.time


def _safe_date(year: int, month: int, day: int) -> dt.date | None:
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


def _next_occurrence(month: int, day: int, today: dt.date) -> dt.date | None:
    for offset in range(_LAST_YEAR_OFFSET + 1):
        candidate = _safe_date(today.year + offset, month, day)
        if candidate is not None and candidate >= today:
            return candidate
    return None


def _resolve_year(
    month: int,
    day: int,
    year_text: str | None,
    today: dt.date,
) -> dt.date | None:
    if year_text is None:
        return _next_occurrence(month, day, today)
    year = int(year_text)
    if len(year_text) <= _TWO_DIGIT_YEAR_LIMIT:
        year += 2000
    return _safe_date(year, month, day)


def _relative_candidates(folded: str, today: dt.date) -> list[_DateCandidate]:
    candidates: list[_DateCandidate] = []
    for match in _RELATIVE_RE.finditer(folded):
        word = re.sub(r"\s+", " ", match.group(1))
        if word == "hoy":
            value = today
        elif word == "manana":
            value = today + dt.timedelta(days=1)
        else:
            value = today + dt.timedelta(days=2)
        candidates.append(_DateCandidate(match.start(), match.end(), value, DateKind.RELATIVE))
    return candidates


def _weekday_candidates(folded: str, today: dt.date) -> list[_DateCandidate]:
    candidates: list[_DateCandidate] = []
    for match in _WEEKDAY_RE.finditer(folded):
        modifier = match.group(1)
        target = _WEEKDAYS[match.group(2)]
        delta = (target - today.weekday()) % _DAYS_IN_WEEK or _DAYS_IN_WEEK
        value = today + dt.timedelta(days=delta)
        if (
            modifier in {"proximo", "proxima"}
            and "semana" in folded
            and value.isocalendar()[:2] == today.isocalendar()[:2]
        ):
            value += dt.timedelta(days=_NEXT_WEEK_OFFSET)
        candidates.append(_DateCandidate(match.start(), match.end(), value, DateKind.WEEKDAY))
    return candidates


def _written_candidates(folded: str, today: dt.date) -> list[_DateCandidate]:
    candidates: list[_DateCandidate] = []
    for match in _WRITTEN_DATE_RE.finditer(folded):
        month = _MONTHS[match.group(2)]
        value = _resolve_year(month, int(match.group(1)), match.group(3), today)
        if value is not None:
            candidates.append(_DateCandidate(match.start(), match.end(), value, DateKind.WRITTEN))
    for match in _SHORT_DATE_RE.finditer(folded):
        month = _MONTH_ABBREVIATIONS[match.group(2)]
        value = _resolve_year(month, int(match.group(1)), match.group(3), today)
        if value is not None:
            candidates.append(_DateCandidate(match.start(), match.end(), value, DateKind.WRITTEN))
    return candidates


def _numeric_candidates(folded: str, today: dt.date) -> list[_DateCandidate]:
    candidates: list[_DateCandidate] = []
    for match in _NUMERIC_DATE_RE.finditer(folded):
        value = _resolve_year(int(match.group(2)), int(match.group(1)), match.group(3), today)
        if value is not None:
            candidates.append(_DateCandidate(match.start(), match.end(), value, DateKind.NUMERIC))
    return candidates


def _iso_candidates(folded: str) -> list[_DateCandidate]:
    candidates: list[_DateCandidate] = []
    for match in _ISO_DATE_RE.finditer(folded):
        value = _safe_date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        if value is not None:
            candidates.append(_DateCandidate(match.start(), match.end(), value, DateKind.ISO))
    return candidates


def _select_non_overlapping(candidates: list[_DateCandidate]) -> list[_DateCandidate]:
    ordered = sorted(candidates, key=lambda item: (item.start, -(item.end - item.start)))
    selected: list[_DateCandidate] = []
    for candidate in ordered:
        if all(candidate.end <= item.start or candidate.start >= item.end for item in selected):
            selected.append(candidate)
    return sorted(selected, key=lambda item: item.start)


def _hour_from_bare(hour: int) -> int:
    if hour == _NOON_HOUR:
        return _NOON_HOUR
    if _BARE_PM_MIN <= hour <= _BARE_PM_MAX:
        return hour + _NOON_HOUR
    return hour


def _safe_time(hour: int, minute: int) -> dt.time | None:
    try:
        return dt.time(hour, minute)
    except ValueError:
        return None


def _time_candidates(folded: str) -> list[_TimeCandidate]:  # noqa: PLR0912 - one branch per syntax form
    candidates: list[_TimeCandidate] = []
    for match in _MIDDAY_RE.finditer(folded):
        candidates.append(_TimeCandidate(match.start(), match.end(), dt.time(12, 0)))
    for match in _CLOCK_RE.finditer(folded):
        value = _safe_time(int(match.group(1)), int(match.group(2)))
        if value is not None:
            candidates.append(_TimeCandidate(match.start(), match.end(), value))
    for match in _AMPM_RE.finditer(folded):
        hour = int(match.group(1))
        minute = int(match.group(2) or 0)
        marker = match.group(3).replace(".", "")
        if marker == "am":
            hour = 0 if hour == _NOON_HOUR else hour
        elif hour < _NOON_HOUR:
            hour += 12
        value = _safe_time(hour, minute)
        if value is not None:
            candidates.append(_TimeCandidate(match.start(), match.end(), value))
    for match in _DAYPART_RE.finditer(folded):
        hour = int(match.group(1))
        part = match.group(2)
        if part == "manana":
            hour = 0 if hour == _NOON_HOUR else hour
        elif hour < _NOON_HOUR:
            hour += 12
        value = _safe_time(hour % 24, 0)
        if value is not None:
            candidates.append(_TimeCandidate(match.start(), match.end(), value))
    for match in _BARE_HOUR_RE.finditer(folded):
        value = _safe_time(_hour_from_bare(int(match.group(1))), 0)
        if value is not None:
            candidates.append(_TimeCandidate(match.start(), match.end(), value))

    ordered = sorted(candidates, key=lambda item: (item.start, -(item.end - item.start)))
    selected: list[_TimeCandidate] = []
    for candidate in ordered:
        if all(candidate.end <= item.start or candidate.start >= item.end for item in selected):
            selected.append(candidate)
    return sorted(selected, key=lambda item: item.start)


def _attach_time(
    candidate: _DateCandidate,
    window_end: int,
    times: list[_TimeCandidate],
    used: set[int],
) -> _TimeCandidate | None:
    for index, item in enumerate(times):
        if index in used:
            continue
        if candidate.end <= item.start < window_end and item.start - candidate.end <= _MAX_TIME_GAP:
            used.add(index)
            return item
    best: tuple[int, _TimeCandidate] | None = None
    for index, item in enumerate(times):
        if index in used:
            continue
        if (
            item.end <= candidate.start
            and candidate.start - item.end <= _MAX_TIME_BEFORE_GAP
            and (best is None or item.end > best[1].end)
        ):
            best = (index, item)
    if best is None:
        return None
    used.add(best[0])
    return best[1]


def parse_times_es(text: str) -> list[ParsedTime]:
    """Return every standalone time expression found in ``text``."""
    folded = fold_text(text)
    return [
        ParsedTime(time=item.value, span=(item.start, item.end))
        for item in _time_candidates(folded)
    ]


def parse_dates_es(text: str, now: dt.datetime) -> list[ParsedDate]:
    """Return the dates of ``text`` resolved against ``now``, with times when adjacent."""
    today = now.date()
    folded = fold_text(text)
    candidates = _select_non_overlapping(
        [
            *_relative_candidates(folded, today),
            *_weekday_candidates(folded, today),
            *_written_candidates(folded, today),
            *_iso_candidates(folded),
            *_numeric_candidates(folded, today),
        ]
    )
    times = _time_candidates(folded)
    used: set[int] = set()
    parsed: list[ParsedDate] = []
    for index, candidate in enumerate(candidates):
        window_end = candidates[index + 1].start if index + 1 < len(candidates) else len(folded)
        attached = _attach_time(candidate, window_end, times, used)
        parsed.append(
            ParsedDate(
                date=candidate.value,
                time=attached.value if attached is not None else None,
                kind=candidate.kind,
                span=(candidate.start, candidate.end),
            )
        )
    return parsed


def parse_birth_dates(text: str, today: dt.date) -> list[dt.date]:
    """Return valid day-first birth dates (year 1900..today) in source order."""
    folded = fold_text(text)
    found: list[tuple[int, dt.date]] = []
    for match in _BIRTH_ISO_RE.finditer(folded):
        value = _safe_date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        if value is not None:
            found.append((match.start(), value))
    for match in _BIRTH_NUMERIC_RE.finditer(folded):
        value = _safe_date(int(match.group(3)), int(match.group(2)), int(match.group(1)))
        if value is not None:
            found.append((match.start(), value))
    for match in _BIRTH_WRITTEN_LONG_RE.finditer(folded):
        value = _safe_date(int(match.group(3)), _MONTHS[match.group(2)], int(match.group(1)))
        if value is not None:
            found.append((match.start(), value))
    for match in _BIRTH_WRITTEN_SHORT_RE.finditer(folded):
        value = _safe_date(int(match.group(3)), _MONTHS[match.group(2)], int(match.group(1)))
        if value is not None:
            found.append((match.start(), value))

    results: list[dt.date] = []
    for _, value in sorted(found, key=lambda item: item[0]):
        if _MIN_BIRTH_YEAR <= value.year <= today.year and value not in results:
            results.append(value)
    return results
