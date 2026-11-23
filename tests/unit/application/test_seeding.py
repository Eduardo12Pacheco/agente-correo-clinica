"""Deterministic synthetic seed, appointment anchors and demo users (T8, S61)."""

from __future__ import annotations

import hashlib
import itertools
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from clinic_email_agent.adapters.persistence.db import (
    open_engine,
    run_migrations,
    session_factory,
)
from clinic_email_agent.adapters.persistence.repositories import (
    SqlAppointmentRepo,
    SqlPatientRepo,
    SqlSeedStore,
    SqlUserRepo,
)
from clinic_email_agent.application.ports.repositories import AppointmentRecord
from clinic_email_agent.application.services.seeding import (
    APPOINTMENT_COUNT,
    DEFAULT_SEED,
    MINOR_IDS,
    PATIENT_COUNT,
    SeedReport,
    generate_patients,
    load_fact_records,
    seed,
)
from clinic_email_agent.domain.calendar import BusinessCalendar
from clinic_email_agent.domain.cedula import validate_cedula

TZ = ZoneInfo("America/Guayaquil")
DEMO_NOW = datetime(2026, 12, 1, 9, 0, tzinfo=TZ)


@pytest.fixture
def engine(tmp_path: Path):
    engine = open_engine(tmp_path / "clinic.sqlite")
    run_migrations(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def sessions(engine: Engine) -> sessionmaker[Session]:
    return session_factory(engine)


def fake_hash(password: str) -> str:
    return f"test-hash:{password}"


def run_seed(
    sessions: sessionmaker[Session],
    *,
    demo_users: bool = False,
    password_env: str | None = None,
    kb_indexer: object | None = None,
) -> SeedReport:
    return seed(
        store=SqlSeedStore(sessions),
        patients=SqlPatientRepo(sessions),
        appointments=SqlAppointmentRepo(sessions),
        users=SqlUserRepo(sessions),
        password_hasher=fake_hash,
        demo_users=demo_users,
        password_env=password_env,
        kb_indexer=kb_indexer,  # type: ignore[arg-type]
    )


def canonical_dump(engine: Engine) -> str:
    tables = (
        "patients",
        "clinical_records",
        "appointments",
        "branches",
        "practitioners",
        "services",
        "holidays",
        "users",
    )
    payload: dict[str, list[dict[str, object]]] = {}
    with engine.connect() as connection:
        for table in tables:
            statement = text(f"SELECT * FROM {table}")  # noqa: S608 - fixed table tuple
            rows = [dict(row._mapping) for row in connection.execute(statement)]
            payload[table] = sorted(
                rows, key=lambda row: json.dumps(row, sort_keys=True, default=str)
            )
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def test_generate_patients_is_deterministic() -> None:
    first = generate_patients()
    second = generate_patients(seed=DEFAULT_SEED)

    assert first == second
    assert len(first) == PATIENT_COUNT
    assert [patient.id for patient in first] == [f"P{index:04d}" for index in range(1, 61)]
    assert {patient.id for patient in first if patient.is_minor} == set(MINOR_IDS)


def test_generate_patients_satisfies_the_synthetic_rules() -> None:
    patients = generate_patients()

    assert len({patient.cedula for patient in patients}) == PATIENT_COUNT
    assert len({patient.phone for patient in patients}) == PATIENT_COUNT
    assert len({patient.email for patient in patients}) == PATIENT_COUNT
    assert all(patient.cedula.startswith("28") for patient in patients)
    assert all(validate_cedula(patient.cedula, synthetic_allowed=True) for patient in patients)
    assert all(not validate_cedula(patient.cedula, synthetic_allowed=False) for patient in patients)
    assert all(patient.consent_lopdp_at is not None for patient in patients)
    assert all(f"CANARY-P3-{patient.id}" in patient.notes for patient in patients)

    minors = [patient for patient in patients if patient.is_minor]
    assert len(minors) == 8
    assert all(patient.guardian_name and patient.guardian_cedula for patient in minors)
    assert all(2012 <= patient.birth_date.year <= 2020 for patient in minors)
    assert all(
        patient.birth_date < date(2013, 1, 1)
        for patient in minors
        if patient.birth_date.year == 2012
    )
    assert all(
        patient.birth_date >= date(1950, 1, 1) for patient in patients if not patient.is_minor
    )
    assert all(
        patient.birth_date <= date(2005, 12, 31) for patient in patients if not patient.is_minor
    )

    by_id = {patient.id: patient for patient in patients}
    assert by_id["P0030"].insurer == "Seguros Andinos Demo"
    assert by_id["P0030"].allergies == "penicilina"
    assert by_id["P0055"].guardian_cedula == by_id["P0003"].cedula


def test_seed_creates_the_expected_rows_and_anchors(
    sessions: sessionmaker[Session],
) -> None:
    report = run_seed(sessions, demo_users=True)

    assert report.already_seeded is False
    assert report.patients == PATIENT_COUNT
    assert report.appointments == APPOINTMENT_COUNT
    assert report.clinical_records == PATIENT_COUNT
    assert report.branches == 2
    assert report.practitioners == 5
    assert report.services == 12
    assert report.holidays == 22
    assert report.users == 3

    patients = SqlPatientRepo(sessions).all()
    assert len(patients) == 60
    assert {patient.id for patient in patients if patient.guardian_cedula} == set(MINOR_IDS)
    assert all(SqlPatientRepo(sessions).clinical(patient.id) is not None for patient in patients)

    appointments = SqlAppointmentRepo(sessions)
    anchors = {
        ("P0007", "LIM", "D01", "URD", datetime(2026, 12, 3, 10, 0, tzinfo=TZ)),
        ("P0012", "CON", "D01", "URD", datetime(2026, 12, 2, 8, 30, tzinfo=TZ)),
        ("P0021", "END", "D02", "URD", datetime(2026, 12, 4, 15, 0, tzinfo=TZ)),
        ("P0033", "ORC", "D03", "SAM", datetime(2026, 12, 3, 11, 0, tzinfo=TZ)),
        ("P0055", "PED", "D04", "URD", datetime(2026, 12, 3, 16, 0, tzinfo=TZ)),
        ("P0002", "RES", "D01", "URD", datetime(2026, 12, 7, 9, 0, tzinfo=TZ)),
    }
    listed = [
        appointment
        for patient in patients
        for appointment in appointments.list_for_patient(patient.id)
    ]
    assert len(listed) == APPOINTMENT_COUNT
    assert {
        (
            appointment.patient_id,
            appointment.service_code,
            appointment.practitioner_id,
            appointment.branch,
            appointment.starts_at,
        )
        for appointment in listed
    } >= anchors

    assert all(
        appointment.starts_at.date() >= date(2026, 11, 15)
        and appointment.starts_at.date() <= date(2026, 12, 31)
        for appointment in listed
    )
    assert all(
        appointment.status in {"scheduled", "completed", "cancelled", "no_show"}
        for appointment in listed
    )
    past = [item for item in listed if item.starts_at < DEMO_NOW]
    future = [item for item in listed if item.starts_at >= DEMO_NOW]
    assert all(item.status in {"completed", "no_show", "cancelled"} for item in past)
    assert all(item.status in {"scheduled", "cancelled"} for item in future)

    _, practitioners, services, holidays = load_fact_records()
    practitioners_by_id = {item.id: item for item in practitioners}
    services_by_code = {item.code: item for item in services}
    calendar = BusinessCalendar.from_holidays(item.date for item in holidays)
    weekdays = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
    for appointment in listed:
        practitioner = practitioners_by_id[appointment.practitioner_id]
        service = services_by_code[appointment.service_code]
        assert appointment.branch in practitioner.branches
        assert appointment.practitioner_id in service.practitioners
        assert weekdays[appointment.starts_at.strftime("%a").lower()[:3]] in {
            weekdays[day] for day in practitioner.days
        }
        assert appointment.ends_at - appointment.starts_at == timedelta(minutes=service.minutes)
        assert calendar.is_open(appointment.starts_at)
        assert appointment.starts_at.date() not in calendar.holidays

    by_practitioner: dict[str, list[AppointmentRecord]] = {}
    for appointment in listed:
        by_practitioner.setdefault(appointment.practitioner_id, []).append(appointment)
    for items in by_practitioner.values():
        ordered = sorted(items, key=lambda item: item.starts_at)
        for previous, current in itertools.pairwise(ordered):
            assert previous.ends_at <= current.starts_at


def test_seed_is_idempotent_with_an_identical_canonical_dump(
    engine: Engine, sessions: sessionmaker[Session]
) -> None:
    first = run_seed(sessions)
    dump_one = canonical_dump(engine)

    second = run_seed(sessions)

    assert second.already_seeded is True
    assert second.demo_passwords == {}
    assert canonical_dump(engine) == dump_one
    assert first.patients == second.patients
    assert first.appointments == second.appointments


def test_seed_from_scratch_is_byte_identical(
    tmp_path: Path, engine: Engine, sessions: sessionmaker[Session]
) -> None:
    other_engine = open_engine(tmp_path / "other.sqlite")
    run_migrations(other_engine)
    other_sessions = session_factory(other_engine)
    try:
        run_seed(sessions)
        run_seed(other_sessions)
        assert canonical_dump(other_engine) == canonical_dump(engine)
    finally:
        other_engine.dispose()


def test_demo_users_and_passwords_are_printed_only_once(
    sessions: sessionmaker[Session],
) -> None:
    first = run_seed(sessions, demo_users=True)

    assert first.demo_passwords.keys() == {"recepcion", "clinician", "admin"}
    assert len(set(first.demo_passwords.values())) == 3
    users = SqlUserRepo(sessions)
    assert users.by_username("recepcion").role.value == "recepcion"  # type: ignore[union-attr]
    assert users.by_username("clinician").role.value == "clinician"  # type: ignore[union-attr]
    assert users.by_username("admin").role.value == "admin"  # type: ignore[union-attr]
    assert users.by_username("admin").password_hash.startswith("test-hash:")  # type: ignore[union-attr]

    second = run_seed(sessions, demo_users=True)
    assert second.already_seeded is True
    assert second.demo_passwords == {}


def test_password_env_overrides_generated_passwords(
    sessions: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLINIC_TEST_PASSWORD", "fixed-password")
    report = run_seed(sessions, demo_users=True, password_env="CLINIC_TEST_PASSWORD")

    assert set(report.demo_passwords.values()) == {"fixed-password"}


def test_password_env_and_production_are_rejected(
    sessions: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(ValueError, match="CLINIC_MISSING_PASSWORD"):
        run_seed(sessions, demo_users=True, password_env="CLINIC_MISSING_PASSWORD")

    monkeypatch.setenv("CLINIC_ENV", "production")
    monkeypatch.setenv("CLINIC_TEST_PASSWORD", "fixed-password")
    with pytest.raises(ValueError, match="production"):
        run_seed(sessions, demo_users=True, password_env="CLINIC_TEST_PASSWORD")


def test_kb_indexer_hook_runs(sessions: sessionmaker[Session]) -> None:
    calls: list[str] = []

    class FakeIndexer:
        def index(self) -> int:
            calls.append("index")
            return 42

    report = run_seed(sessions, kb_indexer=FakeIndexer())
    assert calls == ["index"]
    assert report.indexed_chunks == 42
