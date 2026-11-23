"""Identity verification engine per CLINIC.md section 5 (S28, S29, S30, D28).

Verification factors are cédula plus birth date, both matching the same patient.
A guardian is verified with the guardian cédula plus the minor's birth date and
is granted access to that minor only. Three full mismatches lock the thread for
fifteen minutes and every later message during the lock ignores its factors.
"""

from __future__ import annotations

import hmac
import re
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from typing import Protocol

from pydantic import BaseModel, ConfigDict
from pydantic import Field as PydanticField

from clinic_email_agent.domain.cedula import normalise_cedula, validate_cedula
from clinic_email_agent.domain.dates_es import parse_birth_dates
from clinic_email_agent.domain.enums import IdentityStatus
from clinic_email_agent.domain.models import IdentityState

__all__ = [
    "Factors",
    "PatientIdentity",
    "PatientLookup",
    "extract_factors",
    "verify",
]

MAX_ATTEMPTS = 3
LOCK_MINUTES = 15
_CEDULA_RE = re.compile(r"(?<!\d)(?:\d[\s\-.]*){9}\d(?!\d)")
_SEPARATOR_RE = re.compile(r"[\s\-.]")

_PUBLIC_REASONS: dict[IdentityStatus, str] = {
    IdentityStatus.NOT_REQUESTED: "identity_not_requested",
    IdentityStatus.UNVERIFIED: "identity_request",
    IdentityStatus.VERIFIED: "identity_verified",
    IdentityStatus.FAILED: "identity_failed",
    IdentityStatus.LOCKED: "identity_locked",
}


class PatientIdentity(BaseModel):
    """The subset of a patient record the identity engine needs."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    patient_id: str
    cedula: str
    birth_date: date
    email: str | None = None
    guardian_cedula: str | None = None
    guardian_name: str | None = None


class Factors(BaseModel):
    """Validated identity factors extracted from the message body."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    cedulas: list[str] = PydanticField(default_factory=list)
    birth_dates: list[date] = PydanticField(default_factory=list)

    @property
    def complete(self) -> bool:
        """A pair needs at least one valid cédula and one birth date."""
        return bool(self.cedulas and self.birth_dates)


class PatientLookup(Protocol):
    """Read-only patient lookup provided by the persistence layer."""

    def by_cedula(self, cedula: str) -> PatientIdentity | None: ...

    def minors_by_guardian_cedula(self, cedula: str) -> list[PatientIdentity]: ...

    def by_email(self, addr: str) -> PatientIdentity | None: ...


def _dedupe[T](values: Sequence[T]) -> list[T]:
    result: list[T] = []
    for value in values:
        if value not in result:
            result.append(value)
    return result


def extract_factors(
    text: str,
    today: date,
    synthetic_allowed: bool,
) -> Factors:
    """Extract validated cédulas and birth dates from untrusted message text."""
    cedulas: list[str] = []
    for match in _CEDULA_RE.finditer(text):
        digits = normalise_cedula(_SEPARATOR_RE.sub("", match.group(0)))
        if validate_cedula(digits, synthetic_allowed=synthetic_allowed):
            cedulas.append(digits)
    return Factors(
        cedulas=_dedupe(cedulas),
        birth_dates=_dedupe(parse_birth_dates(text, today)),
    )


def _birth_matches(candidate: date, known: Sequence[date]) -> bool:
    return any(hmac.compare_digest(candidate.isoformat(), item.isoformat()) for item in known)


def _match(factors: Factors, lookup: PatientLookup) -> tuple[PatientIdentity, str | None] | None:
    for cedula in factors.cedulas:
        patient = lookup.by_cedula(cedula)
        if patient is not None and _birth_matches(patient.birth_date, factors.birth_dates):
            return patient, None
    for cedula in factors.cedulas:
        for minor in lookup.minors_by_guardian_cedula(cedula):
            if _birth_matches(minor.birth_date, factors.birth_dates):
                return minor, minor.patient_id
    return None


def _sender_signals(
    sender_addr: str | None,
    lookup: PatientLookup,
    verified: PatientIdentity | None,
) -> list[str]:
    if sender_addr is None:
        return []
    sender_patient = lookup.by_email(sender_addr)
    signals: list[str] = []
    if sender_patient is not None:
        signals.append("sender_matches_patient_email")
    if verified is None:
        return signals
    if sender_patient is None:
        signals.append("sender_not_registered_email")
    elif sender_patient.patient_id != verified.patient_id:
        signals.append("sender_mismatch_other_patient")
    return signals


def _found(factors: Factors) -> list[str]:
    found: list[str] = []
    if factors.cedulas:
        found.append("cedula")
    if factors.birth_dates:
        found.append("birth_date")
    return found


def _state(  # noqa: PLR0913 - explicit state fields keep the update atomic
    state: IdentityState,
    *,
    status: IdentityStatus,
    attempts: int,
    patient_id: str | None = None,
    guardian_of: str | None = None,
    locked_until: datetime | None = None,
    factors_found: list[str] | None = None,
    signals: list[str] | None = None,
) -> IdentityState:
    return state.model_copy(
        update={
            "status": status,
            "attempts": attempts,
            "patient_id": patient_id,
            "guardian_of": guardian_of,
            "locked_until": locked_until,
            "factors_found": factors_found or [],
            "signals": signals or [],
            "public_reason": _PUBLIC_REASONS[status],
        }
    )


def verify(
    factors: Factors,
    lookup: PatientLookup,
    state: IdentityState,
    now: datetime,
    sender_addr: str | None = None,
) -> IdentityState:
    """Apply the identity state machine and return the next state."""
    if state.status is IdentityStatus.LOCKED:
        if state.locked_until is not None and now < state.locked_until:
            return state.model_copy(update={"signals": _sender_signals(sender_addr, lookup, None)})
        state = _state(
            state,
            status=IdentityStatus.NOT_REQUESTED,
            attempts=0,
            signals=[],
        )

    found = _found(factors)
    if not factors.complete:
        return _state(
            state,
            status=IdentityStatus.UNVERIFIED,
            attempts=state.attempts,
            factors_found=found,
            signals=_sender_signals(sender_addr, lookup, None),
        )

    match = _match(factors, lookup)
    if match is not None:
        patient, guardian_of = match
        return _state(
            state,
            status=IdentityStatus.VERIFIED,
            attempts=0,
            patient_id=patient.patient_id,
            guardian_of=guardian_of,
            factors_found=found,
            signals=_sender_signals(sender_addr, lookup, patient),
        )

    attempts = state.attempts + 1
    if attempts >= MAX_ATTEMPTS:
        return _state(
            state,
            status=IdentityStatus.LOCKED,
            attempts=MAX_ATTEMPTS,
            locked_until=now + timedelta(minutes=LOCK_MINUTES),
            factors_found=found,
            signals=_sender_signals(sender_addr, lookup, None),
        )
    return _state(
        state,
        status=IdentityStatus.FAILED,
        attempts=attempts,
        factors_found=found,
        signals=_sender_signals(sender_addr, lookup, None),
    )
