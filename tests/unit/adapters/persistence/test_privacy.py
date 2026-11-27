"""LOPDP erasure service tests (S39, D34)."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.orm import sessionmaker

from clinic_email_agent.adapters.persistence import repositories
from clinic_email_agent.adapters.persistence.db import open_engine, run_migrations, session_factory
from clinic_email_agent.adapters.persistence.rawstore import FilesystemRawStore
from clinic_email_agent.application.ports.repositories import (
    AppointmentRecord,
    ClinicalRecord,
    MessageRecord,
    PatientRecord,
)
from clinic_email_agent.application.services.audit import AuditService
from clinic_email_agent.application.services.privacy import PrivacyService
from clinic_email_agent.domain.clock import FixedClock

TZ = ZoneInfo("America/Guayaquil")
NOW = datetime(2026, 12, 1, 9, 0, tzinfo=TZ)

PATIENT = PatientRecord(
    id="P0001",
    full_name="Ana María Vélez",
    cedula="2812345678",
    birth_date=date(1990, 3, 15),
    sex="F",
    phone="+593 99 000 1001",
    email="ana.velez@paciente.example",
    consent_lopdp_at=NOW,
)


@pytest.fixture
def stack(tmp_path: Path):
    engine = open_engine(tmp_path / "privacy.sqlite")
    run_migrations(engine)
    sessions: sessionmaker = session_factory(engine)
    raw_root = tmp_path / "mail"
    raw_store = FilesystemRawStore(raw_root)
    patients = repositories.SqlPatientRepo(sessions)
    messages = repositories.SqlMessageRepo(sessions)
    audit = repositories.SqlAuditRepo(sessions, engine)
    patients.save(PATIENT)
    patients.save_clinical(
        ClinicalRecord(
            patient_id="P0001",
            allergies="penicilina",
            notes="CANARY-P3-P0001",
            treatment_plan="limpieza",
            last_diagnosis="gingivitis",
        )
    )
    repositories.SqlAppointmentRepo(sessions).save(
        AppointmentRecord(
            id="a1",
            patient_id="P0001",
            practitioner_id="D01",
            service_code="LIM",
            branch="URD",
            starts_at=NOW,
            ends_at=NOW,
            status="scheduled",
        )
    )
    digest = raw_store.put(b"From: ana.velez@paciente.example\r\nSubject: hola\r\n\r\nbody")
    messages.add(
        MessageRecord(
            id="m1",
            account_id="sim",
            folder="INBOX",
            uid=1,
            direction="in",
            from_addr="ana.velez@paciente.example",
            to=["citas@ceibo-dental.example"],
            subject="hola",
            date=NOW,
            received_at=NOW,
            raw_sha256=digest,
        )
    )
    messages.add(
        MessageRecord(
            id="m2",
            account_id="sim",
            folder="INBOX",
            uid=2,
            direction="in",
            message_id_header="<m2@example>",
            from_addr="otro@paciente.example",
            to=["citas@ceibo-dental.example"],
            subject="otro",
            date=NOW,
            received_at=NOW,
            raw_sha256=raw_store.put(b"other"),
        )
    )
    clock = FixedClock(NOW)
    service = PrivacyService(patients, messages, raw_store, AuditService(audit, clock), clock)
    return engine, sessions, raw_store, service, audit, digest


def _all_text_values(sessions: sessionmaker) -> list[str]:
    values: list[str] = []
    with sessions() as session:
        inspector = inspect(session.get_bind())
        for table in inspector.get_table_names():
            if table == "alembic_version":
                continue
            columns = inspector.get_columns(table)
            text_columns = [
                column["name"]
                for column in columns
                if "CHAR" in str(column["type"]).upper()
                or "TEXT" in str(column["type"]).upper()
                or "JSON" in str(column["type"]).upper()
            ]
            if not text_columns:
                continue
            selected = ", ".join(f'"{name}"' for name in text_columns)
            for row in session.execute(
                text(f'SELECT {selected} FROM "{table}"')  # noqa: S608 - names from the inspector
            ):
                for value in row:
                    if value is not None:
                        values.append(str(value))
    return values


def test_erase_anonymises_every_text_column(stack) -> None:
    engine, sessions, raw_store, service, audit, digest = stack
    result = service.erase("P0001")
    assert result.raw_files_deleted == 1
    assert result.messages_anonymised == 1
    assert raw_store.exists(digest) is False
    joined = "\n".join(_all_text_values(sessions))
    for sensitive in (
        "Ana María Vélez",
        "2812345678",
        "ana.velez@paciente.example",
        "+593 99 000 1001",
        "penicilina",
        "CANARY-P3-P0001",
    ):
        assert sensitive not in joined
    assert audit.verify().ok is True
    with sessions() as session:
        remaining = session.execute(
            text("SELECT COUNT(*) FROM appointments WHERE patient_id = 'P0001'")
        ).scalar_one()
    assert remaining == 0
    engine.dispose()


def test_erase_audit_event_has_no_pii_and_keeps_the_chain(stack) -> None:
    engine, _sessions, _raw_store, service, audit, _digest = stack
    service.erase("P0001")
    tail = audit.tail(1)
    assert tail[0].event == "privacy.erased"
    serialised = json.dumps(tail[0].payload, ensure_ascii=False)
    for sensitive in ("Ana María", "2812345678", "ana.velez", "1001", "penicilina"):
        assert sensitive not in serialised
    assert "patient_hash" in tail[0].payload
    assert audit.verify().ok is True
    engine.dispose()


def test_erase_unknown_patient_raises(tmp_path: Path) -> None:
    engine = open_engine(tmp_path / "empty.sqlite")
    run_migrations(engine)
    sessions = session_factory(engine)
    audit = repositories.SqlAuditRepo(sessions, engine)
    clock = FixedClock(NOW)
    service = PrivacyService(
        repositories.SqlPatientRepo(sessions),
        repositories.SqlMessageRepo(sessions),
        FilesystemRawStore(tmp_path / "mail"),
        AuditService(audit, clock),
        clock,
    )
    with pytest.raises(KeyError):
        service.erase("P9999")
    engine.dispose()
