"""In-memory fakes for the ports used by T12 unit and integration tests.

They implement the same Protocols as the SQLAlchemy adapters, so application
code under test never imports an adapter. The fakes are deliberately simple and
record what happened for assertions.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping
from datetime import date, datetime, timedelta
from typing import Any

from clinic_email_agent.application.ports.audit import AuditPort, AuditRow, ChainStatus
from clinic_email_agent.application.ports.events import EventBusPort
from clinic_email_agent.application.ports.knowledge import Retrieved
from clinic_email_agent.application.ports.mail import (
    OutgoingMessage,
    SenderHealth,
    SendReceipt,
)
from clinic_email_agent.application.ports.repositories import (
    AppointmentRecord,
    AutoSendLogRecord,
    ClinicalRecord,
    PatientRecord,
)
from clinic_email_agent.domain.clock import CLINIC_TZ, DEMO_NOW


class FakeAudit(AuditPort):
    """Append-only in-memory audit log."""

    def __init__(self) -> None:
        self.rows: list[AuditRow] = []

    def append(
        self,
        actor: str,
        event: str,
        subject_type: str,
        subject_id: str,
        payload: dict[str, Any],
        *,
        ts: datetime,
    ) -> AuditRow:
        prev_hash = self.rows[-1].hash if self.rows else "0" * 64
        canonical = f"{event}:{subject_id}:{sorted(payload.items())}"
        digest = hashlib.sha256((prev_hash + canonical).encode()).hexdigest()
        row = AuditRow(
            seq=len(self.rows) + 1,
            ts=ts,
            actor=actor,
            event=event,
            subject_type=subject_type,
            subject_id=subject_id,
            payload=payload,
            prev_hash=prev_hash,
            hash=digest,
        )
        self.rows.append(row)
        return row

    def verify(self) -> ChainStatus:
        return ChainStatus(ok=True, events=len(self.rows))

    def tail(self, limit: int = 50) -> list[AuditRow]:
        return self.rows[-limit:]

    def events(self) -> list[str]:
        return [row.event for row in self.rows]


class FakeSender:
    """Sender that records outgoing messages in memory."""

    def __init__(self) -> None:
        self.sent: list[OutgoingMessage] = []

    def send(self, message: OutgoingMessage) -> SendReceipt:
        self.sent.append(message)
        return SendReceipt(
            message_id=f"<{len(self.sent)}@ceibo-dental.example>",
            sent_at=DEMO_NOW,
            raw_sha256="",
        )

    def health(self) -> SenderHealth:
        return SenderHealth(ok=True, detail="fake", provider="fake")


class FakeEventBus(EventBusPort):
    """Event sink that records ``(type, data)`` tuples."""

    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []

    def publish(self, type: str, data: Mapping[str, Any]) -> None:
        self.events.append((type, dict(data)))


class FakeAutoSendLog:
    """In-memory ``AutoSendLogRepo`` with the persisted ack lookup."""

    def __init__(self) -> None:
        self.entries: list[AutoSendLogRecord] = []

    def add(self, entry: AutoSendLogRecord) -> None:
        self.entries.append(entry)

    def count_since(self, recipient_hash: str, kind: str, since: datetime) -> int:
        return sum(
            1
            for entry in self.entries
            if entry.recipient_hash == recipient_hash and entry.kind == kind and entry.ts >= since
        )

    def count_since_any(self, kind: str, since: datetime) -> int:
        return sum(1 for entry in self.entries if entry.kind == kind and entry.ts >= since)

    def has_for_ticket(self, ticket_id: str, kind: str) -> bool:
        return any(entry.ticket_id == ticket_id and entry.kind == kind for entry in self.entries)


class FakePatientRepo:
    """In-memory ``PatientRepo``."""

    def __init__(self, patients: Iterable[PatientRecord] = ()) -> None:
        self.patients: dict[str, PatientRecord] = {patient.id: patient for patient in patients}
        self.clinical: dict[str, ClinicalRecord] = {}

    def save(self, patient: PatientRecord) -> None:
        self.patients[patient.id] = patient

    def all(self) -> list[PatientRecord]:
        return sorted(self.patients.values(), key=lambda patient: patient.id)

    def by_id(self, patient_id: str) -> PatientRecord | None:
        return self.patients.get(patient_id)

    def by_cedula(self, cedula: str) -> PatientRecord | None:
        return next(
            (patient for patient in self.patients.values() if patient.cedula == cedula),
            None,
        )

    def by_email(self, email: str) -> PatientRecord | None:
        return next(
            (
                patient
                for patient in self.patients.values()
                if patient.email.lower() == email.lower()
            ),
            None,
        )

    def minors_by_guardian_cedula(self, cedula: str) -> list[PatientRecord]:
        return sorted(
            (patient for patient in self.patients.values() if patient.guardian_cedula == cedula),
            key=lambda patient: patient.id,
        )

    def search(self, query: str, *, limit: int = 50) -> list[PatientRecord]:
        needle = query.casefold()
        return [
            patient
            for patient in self.all()
            if needle in patient.full_name.casefold() or needle in patient.cedula
        ][:limit]

    def clinical(self, patient_id: str) -> ClinicalRecord | None:
        return self.clinical.get(patient_id)

    def save_clinical(self, record: ClinicalRecord) -> None:
        self.clinical[record.patient_id] = record

    def erase(self, patient_id: str, *, now: datetime) -> bool:
        patient = self.patients.get(patient_id)
        if patient is None:
            return False
        self.patients[patient_id] = patient.model_copy(update={"erased_at": now})
        return True


class FakeAppointmentRepo:
    """In-memory ``AppointmentRepo``."""

    def __init__(self, appointments: Iterable[AppointmentRecord] = ()) -> None:
        self.appointments: dict[str, AppointmentRecord] = {
            appointment.id: appointment for appointment in appointments
        }

    def save(self, appointment: AppointmentRecord) -> None:
        self.appointments[appointment.id] = appointment

    def by_id(self, appointment_id: str) -> AppointmentRecord | None:
        return self.appointments.get(appointment_id)

    def list_for_patient(self, patient_id: str) -> list[AppointmentRecord]:
        return sorted(
            (
                appointment
                for appointment in self.appointments.values()
                if appointment.patient_id == patient_id
            ),
            key=lambda appointment: appointment.starts_at,
        )

    def busy_between(self, start: datetime, end: datetime) -> list[AppointmentRecord]:
        return [
            appointment
            for appointment in self.appointments.values()
            if appointment.starts_at < end
            and appointment.ends_at > start
            and appointment.status != "cancelled"
        ]

    def set_status(self, appointment_id: str, status: str) -> None:
        appointment = self.appointments[appointment_id]
        self.appointments[appointment_id] = appointment.model_copy(update={"status": status})


class FakeKnowledge:
    """Deterministic ``KnowledgePort`` returning configured chunks."""

    def __init__(self, chunks: Iterable[Retrieved] = ()) -> None:
        self.chunks = list(chunks)
        self.queries: list[str] = []

    def search(self, query: str, *, k: int = 5) -> list[Retrieved]:
        self.queries.append(query)
        return self.chunks[:k]


def patient(
    patient_id: str = "P0007",
    *,
    cedula: str = "2800000001",
    birth_date: str = "1990-03-15",
    email: str | None = None,
    name: str = "Ana Torres",
    guardian_cedula: str | None = None,
) -> PatientRecord:
    return PatientRecord(
        id=patient_id,
        full_name=name,
        cedula=cedula,
        birth_date=date.fromisoformat(birth_date),
        sex="F",
        phone="+593 99 000 1007",
        email=email or f"{patient_id.lower()}@paciente.example",
        preferred_branch="URD",
        guardian_cedula=guardian_cedula,
        consent_lopdp_at=DEMO_NOW,
    )


def appointment(
    appointment_id: str = "APT-1",
    *,
    patient_id: str = "P0007",
    starts_at: datetime = datetime(2026, 12, 3, 10, 0, tzinfo=CLINIC_TZ),
    service_code: str = "LIM",
    practitioner_id: str = "D01",
    branch: str = "URD",
    status: str = "scheduled",
) -> AppointmentRecord:
    return AppointmentRecord(
        id=appointment_id,
        patient_id=patient_id,
        practitioner_id=practitioner_id,
        service_code=service_code,
        branch=branch,
        starts_at=starts_at,
        ends_at=starts_at + timedelta(minutes=45),
        status=status,
    )
