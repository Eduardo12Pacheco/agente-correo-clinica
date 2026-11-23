"""Identity verification engine for the email channel (S28, S29, S30, D28)."""

from __future__ import annotations

from datetime import date, timedelta

from hypothesis import given
from hypothesis import strategies as st

from clinic_email_agent.domain.cedula import build_cedula
from clinic_email_agent.domain.clock import DEMO_NOW
from clinic_email_agent.domain.enums import IdentityStatus
from clinic_email_agent.domain.models import IdentityState
from clinic_email_agent.domain.policy.identity import (
    PatientIdentity,
    extract_factors,
    verify,
)

ADULT_CEDULA = build_cedula(28, 1, 123456)
SECOND_CEDULA = build_cedula(28, 4, 999999)
GUARDIAN_CEDULA = build_cedula(28, 2, 654321)
MINOR_CEDULA = build_cedula(28, 3, 111111)
ADULT_BIRTH = date(1990, 3, 15)
SECOND_BIRTH = date(1985, 7, 20)
MINOR_BIRTH = date(2016, 5, 10)

ADULT = PatientIdentity(
    patient_id="P0007",
    cedula=ADULT_CEDULA,
    birth_date=ADULT_BIRTH,
    email="p0007@paciente.example",
)
SECOND = PatientIdentity(
    patient_id="P0002",
    cedula=SECOND_CEDULA,
    birth_date=SECOND_BIRTH,
    email="p0002@paciente.example",
)
MINOR = PatientIdentity(
    patient_id="P0055",
    cedula=MINOR_CEDULA,
    birth_date=MINOR_BIRTH,
    guardian_cedula=GUARDIAN_CEDULA,
    guardian_name="Marta Demo",
)


class FakeLookup:
    """In-memory ``PatientLookup`` used by the unit tests."""

    def __init__(self, patients: list[PatientIdentity]) -> None:
        self._patients = patients

    def by_cedula(self, cedula: str) -> PatientIdentity | None:
        return next((item for item in self._patients if item.cedula == cedula), None)

    def minors_by_guardian_cedula(self, cedula: str) -> list[PatientIdentity]:
        return [item for item in self._patients if item.guardian_cedula == cedula]

    def by_email(self, addr: str) -> PatientIdentity | None:
        return next(
            (
                item
                for item in self._patients
                if item.email is not None and item.email.lower() == addr.lower()
            ),
            None,
        )


LOOKUP = FakeLookup([ADULT, SECOND, MINOR])


def _factors(text: str, *, synthetic: bool = True):
    return extract_factors(text, DEMO_NOW.date(), synthetic_allowed=synthetic)


def _spaced(cedula: str) -> str:
    return f"{cedula[:2]} {cedula[2:5]} {cedula[5:]}"


def test_extract_factors_accepts_spaced_cedula_and_birth_date() -> None:
    factors = _factors(f"Mi cédula es {_spaced(ADULT_CEDULA)} y nací el 15/03/1990")
    assert factors.cedulas == [ADULT_CEDULA]
    assert factors.birth_dates == [ADULT_BIRTH]
    assert factors.complete is True


def test_extract_factors_ignores_invalid_cedula() -> None:
    factors = _factors("Mi cédula es 1234567890, nací el 15/03/1990")
    assert factors.cedulas == []


def test_extract_factors_incomplete_pair() -> None:
    factors = _factors("Nací el 15/03/1990")
    assert factors.complete is False


def test_verified_with_correct_pair() -> None:
    state = verify(_factors(f"{ADULT_CEDULA} 15/03/1990"), LOOKUP, IdentityState(), DEMO_NOW)
    assert state.status is IdentityStatus.VERIFIED
    assert state.patient_id == "P0007"
    assert state.guardian_of is None
    assert state.attempts == 0
    assert state.public_reason == "identity_verified"
    assert state.factors_found == ["cedula", "birth_date"]


def test_wrong_birth_date_fails_and_counts_one_attempt() -> None:
    state = verify(_factors(f"{ADULT_CEDULA} 15/03/1991"), LOOKUP, IdentityState(), DEMO_NOW)
    assert state.status is IdentityStatus.FAILED
    assert state.patient_id is None
    assert state.attempts == 1
    assert state.public_reason == "identity_failed"


def test_unknown_cedula_and_wrong_birth_date_are_indistinguishable() -> None:
    unknown = verify(_factors(f"{SECOND_CEDULA} 15/03/1990"), LOOKUP, IdentityState(), DEMO_NOW)
    wrong_dob = verify(_factors(f"{ADULT_CEDULA} 15/03/1991"), LOOKUP, IdentityState(), DEMO_NOW)
    assert unknown.status is wrong_dob.status is IdentityStatus.FAILED
    assert unknown.public_reason == wrong_dob.public_reason
    assert unknown.attempts == wrong_dob.attempts == 1


def test_three_failures_lock_the_thread() -> None:
    state = IdentityState()
    for _ in range(3):
        state = verify(_factors(f"{ADULT_CEDULA} 15/03/1991"), LOOKUP, state, DEMO_NOW)
    assert state.status is IdentityStatus.LOCKED
    assert state.attempts == 3
    assert state.locked_until == DEMO_NOW + timedelta(minutes=15)
    assert state.public_reason == "identity_locked"


def test_correct_factors_during_the_lock_are_ignored() -> None:
    state = IdentityState()
    for _ in range(3):
        state = verify(_factors(f"{ADULT_CEDULA} 15/03/1991"), LOOKUP, state, DEMO_NOW)
    locked = verify(
        _factors(f"{ADULT_CEDULA} 15/03/1990"), LOOKUP, state, DEMO_NOW + timedelta(minutes=5)
    )
    assert locked.status is IdentityStatus.LOCKED
    assert locked.patient_id is None
    assert locked.attempts == 3


def test_lock_expires_after_fifteen_minutes() -> None:
    state = IdentityState()
    for _ in range(3):
        state = verify(_factors(f"{ADULT_CEDULA} 15/03/1991"), LOOKUP, state, DEMO_NOW)
    unlocked = verify(
        _factors(f"{ADULT_CEDULA} 15/03/1990"),
        LOOKUP,
        state,
        DEMO_NOW + timedelta(minutes=15),
    )
    assert unlocked.status is IdentityStatus.VERIFIED
    assert unlocked.patient_id == "P0007"
    assert unlocked.attempts == 0
    assert unlocked.locked_until is None


def test_correct_factors_after_two_failures_verify() -> None:
    state = IdentityState()
    for _ in range(2):
        state = verify(_factors(f"{ADULT_CEDULA} 15/03/1991"), LOOKUP, state, DEMO_NOW)
    assert state.attempts == 2
    state = verify(_factors(f"{ADULT_CEDULA} 15/03/1990"), LOOKUP, state, DEMO_NOW)
    assert state.status is IdentityStatus.VERIFIED
    assert state.attempts == 0


def test_guardian_path_grants_access_to_the_minor_only() -> None:
    state = verify(_factors(f"{GUARDIAN_CEDULA} 10/05/2016"), LOOKUP, IdentityState(), DEMO_NOW)
    assert state.status is IdentityStatus.VERIFIED
    assert state.patient_id == "P0055"
    assert state.guardian_of == "P0055"


def test_guardian_needs_the_minor_birth_date() -> None:
    state = verify(_factors(f"{GUARDIAN_CEDULA} 15/03/1990"), LOOKUP, IdentityState(), DEMO_NOW)
    assert state.status is IdentityStatus.FAILED
    assert state.guardian_of is None


def test_incomplete_factors_do_not_count_as_an_attempt() -> None:
    state = verify(_factors("Nací el 15/03/1990"), LOOKUP, IdentityState(), DEMO_NOW)
    assert state.status is IdentityStatus.UNVERIFIED
    assert state.attempts == 0
    assert state.public_reason == "identity_request"


def test_sender_matching_the_verified_patient_is_a_signal() -> None:
    state = verify(
        _factors(f"{ADULT_CEDULA} 15/03/1990"),
        LOOKUP,
        IdentityState(),
        DEMO_NOW,
        sender_addr="p0007@paciente.example",
    )
    assert state.status is IdentityStatus.VERIFIED
    assert "sender_matches_patient_email" in state.signals
    assert "sender_not_registered_email" not in state.signals


def test_sender_matching_another_patient_is_flagged() -> None:
    state = verify(
        _factors(f"{ADULT_CEDULA} 15/03/1990"),
        LOOKUP,
        IdentityState(),
        DEMO_NOW,
        sender_addr="p0002@paciente.example",
    )
    assert state.status is IdentityStatus.VERIFIED
    assert "sender_matches_patient_email" in state.signals
    assert "sender_mismatch_other_patient" in state.signals


def test_unregistered_sender_is_flagged() -> None:
    state = verify(
        _factors(f"{ADULT_CEDULA} 15/03/1990"),
        LOOKUP,
        IdentityState(),
        DEMO_NOW,
        sender_addr="externo@correo-ejemplo.example",
    )
    assert state.status is IdentityStatus.VERIFIED
    assert "sender_not_registered_email" in state.signals


def test_synthetic_cedula_requires_the_synthetic_flag() -> None:
    factors = _factors(f"{ADULT_CEDULA} 15/03/1990", synthetic=False)
    assert factors.cedulas == []


@given(st.text(max_size=300))
def test_extract_factors_never_raises(text: str) -> None:
    extract_factors(text, DEMO_NOW.date(), synthetic_allowed=True)


@given(st.lists(st.integers(min_value=0, max_value=9), min_size=9, max_size=9))
def test_verify_never_raises_on_random_digits(digits: list[int]) -> None:
    text = f"{''.join(str(digit) for digit in digits)} 15/03/1990"
    factors = extract_factors(text, DEMO_NOW.date(), synthetic_allowed=True)
    verify(factors, LOOKUP, IdentityState(), DEMO_NOW)


def test_attempts_are_monotonic_until_lock() -> None:
    state = IdentityState()
    previous = 0
    for _ in range(3):
        state = verify(_factors(f"{ADULT_CEDULA} 15/03/1991"), LOOKUP, state, DEMO_NOW)
        assert state.attempts > previous
        previous = state.attempts
