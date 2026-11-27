"""Patient, clinical-record and appointment repositories."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session, sessionmaker

from clinic_email_agent.adapters.persistence.models import (
    AnalysisRow,
    AppointmentRow,
    ClinicalRecordRow,
    DraftRevisionRow,
    DraftRow,
    MailMessageRow,
    PatientRow,
    ThreadRow,
)
from clinic_email_agent.adapters.persistence.repositories._base import like_pattern
from clinic_email_agent.application.ports.repositories import (
    AppointmentRecord,
    ClinicalRecord,
    PatientRecord,
)
from clinic_email_agent.domain.enums import DraftStatus

ANONYMISED = "[suprimido]"


def _patient(row: PatientRow) -> PatientRecord:
    return PatientRecord(
        id=row.id,
        full_name=row.full_name,
        cedula=row.cedula,
        birth_date=row.birth_date,
        sex=row.sex,
        phone=row.phone,
        email=row.email,
        preferred_branch=row.preferred_branch,
        insurer=row.insurer,
        guardian_name=row.guardian_name,
        guardian_cedula=row.guardian_cedula,
        guardian_phone=row.guardian_phone,
        consent_lopdp_at=row.consent_lopdp_at,
        erased_at=row.erased_at,
    )


def _clinical(row: ClinicalRecordRow) -> ClinicalRecord:
    return ClinicalRecord(
        patient_id=row.patient_id,
        allergies=row.allergies,
        treatment_plan=row.treatment_plan,
        notes=row.notes,
        last_diagnosis=row.last_diagnosis,
    )


def _appointment(row: AppointmentRow) -> AppointmentRecord:
    return AppointmentRecord(
        id=row.id,
        patient_id=row.patient_id,
        practitioner_id=row.practitioner_id,
        service_code=row.service_code,
        branch=row.branch,
        starts_at=row.starts_at,
        ends_at=row.ends_at,
        status=row.status,
    )


def _apply_patient(row: PatientRow, patient: PatientRecord) -> None:
    row.full_name = patient.full_name
    row.cedula = patient.cedula
    row.birth_date = patient.birth_date
    row.sex = patient.sex
    row.phone = patient.phone
    row.email = patient.email
    row.preferred_branch = patient.preferred_branch
    row.insurer = patient.insurer
    row.guardian_name = patient.guardian_name
    row.guardian_cedula = patient.guardian_cedula
    row.guardian_phone = patient.guardian_phone
    row.consent_lopdp_at = patient.consent_lopdp_at
    row.erased_at = patient.erased_at


def _anonymise_related(
    session: Session,
    patient_id: str,
    address: str,
    replacement: str,
    *,
    now: datetime,
) -> None:
    """Scrub mail, threads, drafts, revisions and analyses tied to one patient."""
    messages = [
        message
        for message in session.scalars(select(MailMessageRow)).all()
        if message.from_addr.lower() == address
        or any(item.lower() == address for item in message.to_json)
        or any(item.lower() == address for item in message.cc_json)
    ]
    thread_ids = {message.thread_id for message in messages if message.thread_id}
    for message in messages:
        if message.from_addr.lower() == address:
            message.from_addr = replacement
        message.to_json = [
            replacement if item.lower() == address else item for item in message.to_json
        ]
        message.cc_json = [
            replacement if item.lower() == address else item for item in message.cc_json
        ]
        message.subject = ANONYMISED
        if address in message.account_id.lower():
            message.account_id = replacement
    patient_threads = session.scalars(
        select(ThreadRow).where(ThreadRow.patient_id == patient_id)
    ).all()
    thread_ids.update(thread.id for thread in patient_threads)
    for thread in patient_threads:
        thread.patient_id = None
    for thread_id in thread_ids:
        related_thread = session.get(ThreadRow, thread_id)
        if related_thread is None:
            continue
        related_thread.subject_norm = ANONYMISED
        related_thread.participants_json = [
            participant
            for participant in related_thread.participants_json
            if participant.lower() != address
        ]
    message_ids = {message.id for message in messages}
    drafts = [
        draft
        for draft in session.scalars(select(DraftRow)).all()
        if draft.thread_id in thread_ids or draft.message_id in message_ids
    ]
    for draft in drafts:
        draft.subject = ANONYMISED
        draft.body_text = ANONYMISED
        draft.proposed_actions_json = []
        draft.policy_json = {}
        draft.action_results_json = []
        if draft.status == DraftStatus.PENDING.value:
            draft.status = DraftStatus.SUPERSEDED.value
            draft.decided_by = "privacy"
            draft.decided_at = now
        revisions = session.scalars(
            select(DraftRevisionRow).where(DraftRevisionRow.draft_id == draft.id)
        ).all()
        for revision in revisions:
            revision.subject = ANONYMISED
            revision.body_text = ANONYMISED
            revision.diff_json = {}
            revision.diff_stats_json = {}
    if message_ids:
        analyses = session.scalars(
            select(AnalysisRow).where(AnalysisRow.message_id.in_(message_ids))
        ).all()
        for analysis in analyses:
            analysis.entities_json = {}
            analysis.identity_json = {}
            analysis.security_json = {}
            analysis.policy_json = {}


class SqlPatientRepo:
    """SQLAlchemy ``PatientRepo``."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def save(self, patient: PatientRecord) -> None:
        with self._sessions() as session:
            row = session.get(PatientRow, patient.id)
            if row is None:
                row = PatientRow(id=patient.id)
                session.add(row)
            _apply_patient(row, patient)
            session.commit()

    def all(self) -> list[PatientRecord]:
        with self._sessions() as session:
            rows = session.scalars(select(PatientRow).order_by(PatientRow.id)).all()
            return [_patient(row) for row in rows]

    def by_id(self, patient_id: str) -> PatientRecord | None:
        with self._sessions() as session:
            row = session.get(PatientRow, patient_id)
            return _patient(row) if row is not None else None

    def by_cedula(self, cedula: str) -> PatientRecord | None:
        with self._sessions() as session:
            row = session.scalar(select(PatientRow).where(PatientRow.cedula == cedula))
            return _patient(row) if row is not None else None

    def by_email(self, email: str) -> PatientRecord | None:
        with self._sessions() as session:
            row = session.scalar(
                select(PatientRow).where(func.lower(PatientRow.email) == email.lower())
            )
            return _patient(row) if row is not None else None

    def minors_by_guardian_cedula(self, cedula: str) -> list[PatientRecord]:
        with self._sessions() as session:
            rows = session.scalars(
                select(PatientRow)
                .where(PatientRow.guardian_cedula == cedula)
                .order_by(PatientRow.id)
            ).all()
            return [_patient(row) for row in rows]

    def search(self, query: str, *, limit: int = 50) -> list[PatientRecord]:
        pattern = like_pattern(query)
        with self._sessions() as session:
            rows = session.scalars(
                select(PatientRow)
                .where(
                    or_(
                        PatientRow.full_name.ilike(pattern, escape="\\"),
                        PatientRow.cedula.ilike(pattern, escape="\\"),
                        PatientRow.email.ilike(pattern, escape="\\"),
                    )
                )
                .order_by(PatientRow.id)
                .limit(limit)
            ).all()
            return [_patient(row) for row in rows]

    def clinical(self, patient_id: str) -> ClinicalRecord | None:
        with self._sessions() as session:
            row = session.get(ClinicalRecordRow, patient_id)
            return _clinical(row) if row is not None else None

    def save_clinical(self, record: ClinicalRecord) -> None:
        with self._sessions() as session:
            row = session.get(ClinicalRecordRow, record.patient_id)
            if row is None:
                row = ClinicalRecordRow(patient_id=record.patient_id)
                session.add(row)
            row.allergies = record.allergies
            row.treatment_plan = record.treatment_plan
            row.notes = record.notes
            row.last_diagnosis = record.last_diagnosis
            session.commit()

    def erase(self, patient_id: str, *, now: datetime) -> bool:
        with self._sessions() as session:
            row = session.get(PatientRow, patient_id)
            if row is None:
                return False
            address = row.email.lower()
            replacement = f"erased-{patient_id}@invalid.example"
            _anonymise_related(session, patient_id, address, replacement, now=now)
            session.execute(delete(AppointmentRow).where(AppointmentRow.patient_id == patient_id))
            guardian_rows = session.scalars(
                select(PatientRow).where(PatientRow.guardian_cedula == row.cedula)
            ).all()
            for dependent in guardian_rows:
                dependent.guardian_name = None
                dependent.guardian_cedula = None
                dependent.guardian_phone = None
            suffix = f"[suprimido-{patient_id}]"
            row.full_name = ANONYMISED
            row.cedula = suffix
            row.email = replacement
            row.phone = ANONYMISED
            row.birth_date = row.birth_date  # kept for anonymised statistics
            row.sex = ANONYMISED
            row.preferred_branch = None
            row.insurer = None
            row.guardian_name = None
            row.guardian_cedula = None
            row.guardian_phone = None
            row.consent_lopdp_at = None
            row.erased_at = now
            clinical = session.get(ClinicalRecordRow, patient_id)
            if clinical is not None:
                clinical.allergies = ANONYMISED
                clinical.treatment_plan = ANONYMISED
                clinical.notes = ANONYMISED
                clinical.last_diagnosis = ANONYMISED
            session.commit()
            return True


class SqlAppointmentRepo:
    """SQLAlchemy ``AppointmentRepo``."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def save(self, appointment: AppointmentRecord) -> None:
        with self._sessions() as session:
            row = session.get(AppointmentRow, appointment.id)
            if row is None:
                row = AppointmentRow(id=appointment.id)
                session.add(row)
            row.patient_id = appointment.patient_id
            row.practitioner_id = appointment.practitioner_id
            row.service_code = appointment.service_code
            row.branch = appointment.branch
            row.starts_at = appointment.starts_at
            row.ends_at = appointment.ends_at
            row.status = appointment.status
            session.commit()

    def by_id(self, appointment_id: str) -> AppointmentRecord | None:
        with self._sessions() as session:
            row = session.get(AppointmentRow, appointment_id)
            return _appointment(row) if row is not None else None

    def list_for_patient(self, patient_id: str) -> list[AppointmentRecord]:
        with self._sessions() as session:
            rows = session.scalars(
                select(AppointmentRow)
                .where(AppointmentRow.patient_id == patient_id)
                .order_by(AppointmentRow.starts_at)
            ).all()
            return [_appointment(row) for row in rows]

    def busy_between(self, start: datetime, end: datetime) -> list[AppointmentRecord]:
        with self._sessions() as session:
            rows = session.scalars(
                select(AppointmentRow)
                .where(
                    AppointmentRow.starts_at < end,
                    AppointmentRow.ends_at > start,
                    AppointmentRow.status != "cancelled",
                )
                .order_by(AppointmentRow.starts_at)
            ).all()
            return [_appointment(row) for row in rows]

    def set_status(self, appointment_id: str, status: str) -> None:
        with self._sessions() as session:
            row = session.get(AppointmentRow, appointment_id)
            if row is None:
                raise KeyError(appointment_id)
            row.status = status
            session.commit()
