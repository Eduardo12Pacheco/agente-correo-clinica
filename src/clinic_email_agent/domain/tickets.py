"""Ticket numbers (``CEI-YYYY-NNNNNN``) and subject tags (D21, S16)."""

from __future__ import annotations

import re

TICKET_RE = re.compile(r"CEI-(\d{4})-(\d{6})")
_TICKET_TAG_RE = re.compile(r"\s*\[\s*CEI-\d{4}-\d{6}\s*\]")
_EXACT_TICKET_RE = re.compile(r"CEI-\d{4}-\d{6}")
_MAX_YEAR = 9999
_MAX_SEQUENCE = 999_999


def format_ticket(year: int, number: int) -> str:
    """Format a gap-free ticket number with six digits."""
    if not 1 <= year <= _MAX_YEAR:
        raise ValueError(f"invalid ticket year: {year}")
    if not 1 <= number <= _MAX_SEQUENCE:
        raise ValueError(f"invalid ticket sequence: {number}")
    return f"CEI-{year:04d}-{number:06d}"


def parse_ticket(text: str) -> str | None:
    """Return the first ticket number found in ``text``."""
    match = TICKET_RE.search(text)
    return match.group(0) if match is not None else None


def strip_ticket_tags(subject: str) -> str:
    """Remove every ``[CEI-...]`` tag and normalise surrounding spaces."""
    without_tags = _TICKET_TAG_RE.sub(" ", subject)
    return " ".join(without_tags.split())


def add_ticket_tag(subject: str, number: str) -> str:
    """Append the ticket tag exactly once, replacing any previous tag."""
    if _EXACT_TICKET_RE.fullmatch(number) is None:
        raise ValueError(f"invalid ticket number: {number!r}")
    base = strip_ticket_tags(subject)
    return f"{base} [{number}]".strip()
