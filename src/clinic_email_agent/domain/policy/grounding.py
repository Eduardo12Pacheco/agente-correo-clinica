"""Grounding check: every fact in a draft must come from tool results or chunks (D29, S33)."""

from __future__ import annotations

import re
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from clinic_email_agent.domain.policy.output_filter import AllowedFacts, normalise_fact

_AMOUNT_RE = re.compile(
    r"\$\s?\d+(?:[.,]\d{2})?|\d+(?:[.,]\d{2})?\s?(?:USD|dólares|dolares)",
)
_TIME_RE = re.compile(r"\b\d{1,2}[:h]\d{2}\b")
_PHONE_RE = re.compile(
    r"""
    (?<!\d)
    (?:
        \+\d{1,3}(?:[ .-]?\d){6,12}
        | \(\d{2,3}\)\s?\d{3}[ .-]?\d{4}
        | 0\d{1,2}[ .-]?\d{3}[ .-]?\d{4}
        | 09\d{7}
    )
    (?!\d)
    """,
    re.VERBOSE,
)
_EMAIL_RE = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_URL_RE = re.compile(r"https?://[^\s<>\"')\]]+")
_PHONE_SUFFIX = 9


class UngroundedFact(BaseModel):
    """One fact present in the draft that no tool result or chunk supports."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str
    value: str
    start: int
    end: int


class UngroundedCode:
    """Stable codes for the grounding report."""

    AMOUNT = "amount"
    TIME = "time"
    PHONE = "phone"
    EMAIL = "email"
    URL = "url"


def _variants(code: str, raw: str) -> list[str]:
    variants = [raw]
    if code == UngroundedCode.AMOUNT:
        match = re.search(r"\d+(?:[.,]\d{2})?", raw)
        if match is not None:
            variants.append(match.group(0))
    elif code == UngroundedCode.PHONE:
        digits = re.sub(r"\D", "", raw)
        if len(digits) >= _PHONE_SUFFIX:
            variants.append(digits[-_PHONE_SUFFIX:])
    return variants


def _is_grounded(code: str, value: str, allowed: AllowedFacts) -> bool:
    return any(allowed.contains(variant) for variant in _variants(code, value))


def check_grounding(body: str, allowed: AllowedFacts) -> list[UngroundedFact]:
    """Return every amount/time/phone/email/URL in ``body`` not present in ``allowed``."""
    found: list[UngroundedFact] = []
    for pattern, code in (
        (_AMOUNT_RE, UngroundedCode.AMOUNT),
        (_TIME_RE, UngroundedCode.TIME),
        (_PHONE_RE, UngroundedCode.PHONE),
        (_EMAIL_RE, UngroundedCode.EMAIL),
        (_URL_RE, UngroundedCode.URL),
    ):
        for match in pattern.finditer(body):
            raw = match.group(0).strip()
            if not raw:
                continue
            if _is_grounded(code, raw, allowed):
                continue
            found.append(
                UngroundedFact(
                    code=code,
                    value=raw,
                    start=match.start(),
                    end=match.end(),
                )
            )
    return found


def normalise_values(values: Sequence[str]) -> list[str]:
    """Normalise a list of facts for deterministic comparisons in tests."""
    return [normalise_fact(value) for value in values]
