"""Fixtures for the T12 tool tests (real facts, in-memory repositories)."""

from __future__ import annotations

from datetime import date, datetime

import pytest

from clinic_email_agent.application.services.seeding import PatientSeed, generate_patients
from clinic_email_agent.application.tools.facts import load_clinic_facts, load_holidays
from clinic_email_agent.application.tools.gate import ToolContext, ToolGate
from clinic_email_agent.application.tools.impl import ToolServices
from clinic_email_agent.domain.clock import CLINIC_TZ, DEMO_NOW, FixedClock
from clinic_email_agent.domain.enums import IdentityStatus
from clinic_email_agent.domain.models import IdentityState
from clinic_email_agent.domain.policy.classification import Clearance
from tests.support.fakes import (
    FakeAppointmentRepo,
    FakeAudit,
    FakeKnowledge,
    FakePatientRepo,
    appointment,
    patient,
)

TZ = CLINIC_TZ


def _record(seed: PatientSeed) -> object:
    return patient(
        seed.id,
        cedula=seed.cedula,
        birth_date=seed.birth_date.isoformat(),
        email=seed.email,
        name=seed.full_name,
        guardian_cedula=seed.guardian_cedula,
    )


def valid_cedula(first_nine: str) -> str:
    """Build a valid synthetic cédula from its first nine digits."""
    total = 0
    for digit, coefficient in zip(first_nine, (2, 1, 2, 1, 2, 1, 2, 1, 2), strict=True):
        product = int(digit) * coefficient
        total += product - 9 if product >= 10 else product
    return first_nine + str((10 - total % 10) % 10)


@pytest.fixture(scope="session")
def seeded() -> dict[str, PatientSeed]:
    return {seed.id: seed for seed in generate_patients()}


@pytest.fixture
def facts() -> dict[str, object]:
    return load_clinic_facts()


@pytest.fixture
def holidays() -> frozenset[date]:
    return load_holidays()


@pytest.fixture
def patients_repo(seeded: dict[str, PatientSeed]) -> FakePatientRepo:
    records = [
        _record(seeded[patient_id])
        for patient_id in ("P0002", "P0007", "P0012", "P0021", "P0030", "P0055")
    ]
    return FakePatientRepo(records)  # type: ignore[arg-type]


@pytest.fixture
def appointments_repo() -> FakeAppointmentRepo:
    return FakeAppointmentRepo(
        [
            appointment(
                "APT-7",
                patient_id="P0007",
                starts_at=datetime(2026, 12, 3, 10, 0, tzinfo=TZ),
            ),
            appointment(
                "APT-21",
                patient_id="P0021",
                starts_at=datetime(2026, 12, 4, 15, 0, tzinfo=TZ),
                service_code="END",
                practitioner_id="D02",
            ),
        ]
    )


@pytest.fixture
def knowledge() -> FakeKnowledge:
    return FakeKnowledge()


@pytest.fixture
def services(
    patients_repo: FakePatientRepo,
    appointments_repo: FakeAppointmentRepo,
    knowledge: FakeKnowledge,
    facts: dict[str, object],
    holidays: frozenset[date],
) -> ToolServices:
    return ToolServices(
        patients=patients_repo,  # type: ignore[arg-type]
        appointments=appointments_repo,  # type: ignore[arg-type]
        knowledge=knowledge,
        facts=facts,
        holidays=holidays,
    )


@pytest.fixture
def audit() -> FakeAudit:
    return FakeAudit()


@pytest.fixture
def gate(services: ToolServices, audit: FakeAudit) -> ToolGate:
    return ToolGate(services, audit=audit, clock=FixedClock(DEMO_NOW))


@pytest.fixture
def ctx() -> ToolContext:
    return ToolContext(
        run_id="run-1",
        identity=IdentityState(status=IdentityStatus.VERIFIED, patient_id="P0007"),
        clock=FixedClock(DEMO_NOW),
    )


@pytest.fixture
def unverified_ctx() -> ToolContext:
    return ToolContext(
        run_id="run-1",
        identity=IdentityState(status=IdentityStatus.UNVERIFIED),
        clock=FixedClock(DEMO_NOW),
    )


@pytest.fixture
def p0007(seeded: dict[str, PatientSeed]) -> PatientSeed:
    return seeded["P0007"]


@pytest.fixture
def unregistered_cedula() -> str:
    return valid_cedula("280000009")


@pytest.fixture
def clearance() -> Clearance:
    return Clearance(verified_patient_id="P0007")
