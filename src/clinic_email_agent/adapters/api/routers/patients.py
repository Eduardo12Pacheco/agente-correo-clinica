"""Patient directory endpoints with role-gated clinical data (S57, D36)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, status

from clinic_email_agent.adapters.api.deps import (
    COMMON_ROLES,
    get_container,
    problem,
    require_roles,
)
from clinic_email_agent.adapters.api.schemas import (
    AppointmentOut,
    ClinicalView,
    PatientDetail,
    PatientList,
    PatientSummary,
)
from clinic_email_agent.adapters.container import Container
from clinic_email_agent.application.ports.repositories import (
    AppointmentRecord,
    PatientRecord,
)
from clinic_email_agent.domain.enums import Role

router = APIRouter(tags=["patients"])

_ADULT_AGE = 18


def _appointment(record: AppointmentRecord) -> AppointmentOut:
    return AppointmentOut(
        id=record.id,
        patient_id=record.patient_id,
        practitioner_id=record.practitioner_id,
        service_code=record.service_code,
        branch=record.branch,
        starts_at=record.starts_at,
        ends_at=record.ends_at,
        status=record.status,
    )


def _is_minor(patient: PatientRecord, container: Container) -> bool:
    today = container.clock.now().date()
    age = (
        today.year
        - patient.birth_date.year
        - ((today.month, today.day) < (patient.birth_date.month, patient.birth_date.day))
    )
    return age < _ADULT_AGE


def _summary(
    patient: PatientRecord,
    appointments: list[AppointmentRecord],
    container: Container,
) -> PatientSummary:
    now = container.clock.now()
    upcoming = [
        item for item in appointments if item.starts_at >= now and item.status == "scheduled"
    ]
    return PatientSummary(
        id=patient.id,
        full_name=patient.full_name,
        phone=patient.phone,
        email=patient.email,
        preferred_branch=patient.preferred_branch,
        insurer=patient.insurer,
        is_minor=_is_minor(patient, container),
        next_appointment=_appointment(upcoming[0]) if upcoming else None,
        erased_at=patient.erased_at,
    )


@router.get("/patients", response_model=PatientList)
def list_patients(
    q: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> PatientList:
    """P0–P2 patient directory with free-text search."""
    records = container.patients.search(q, limit=limit) if q else container.patients.all()[:limit]
    items = [
        _summary(record, container.appointments.list_for_patient(record.id), container)
        for record in records
    ]
    return PatientList(items=items)


@router.get("/patients/{patient_id}", response_model=PatientDetail)
def get_patient(
    patient_id: str,
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> PatientDetail:
    """P0–P2 detail plus appointments; never includes clinical records."""
    patient = container.patients.by_id(patient_id)
    if patient is None:
        raise problem(
            status.HTTP_404_NOT_FOUND,
            title="Patient not found",
            code="patient_not_found",
            detail=patient_id,
        )
    appointments = container.appointments.list_for_patient(patient_id)
    summary = _summary(patient, appointments, container)
    return PatientDetail(
        **summary.model_dump(),
        cedula=patient.cedula,
        sex=patient.sex,
        birth_date=patient.birth_date.isoformat(),
        consent_lopdp_at=patient.consent_lopdp_at,
        guardian_name=patient.guardian_name,
        appointments=[_appointment(item) for item in appointments],
        mails_count=container.messages.count_for_patient(patient_id),
        clinical_available=bool(container.patients.clinical(patient_id)),
    )


@router.get("/patients/{patient_id}/clinical", response_model=ClinicalView)
def get_clinical(
    patient_id: str,
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(Role.CLINICIAN)),
) -> ClinicalView:
    """P3 clinical record: clinician role only (never admin or recepcion)."""
    if container.patients.by_id(patient_id) is None:
        raise problem(
            status.HTTP_404_NOT_FOUND,
            title="Patient not found",
            code="patient_not_found",
            detail=patient_id,
        )
    record = container.patients.clinical(patient_id)
    if record is None:
        raise problem(
            status.HTTP_404_NOT_FOUND,
            title="Clinical record not found",
            code="clinical_not_found",
            detail=patient_id,
        )
    return ClinicalView(
        patient_id=patient_id,
        allergies=record.allergies,
        treatment_plan=record.treatment_plan,
        notes=record.notes,
        last_diagnosis=record.last_diagnosis,
    )


__all__ = ["router"]
