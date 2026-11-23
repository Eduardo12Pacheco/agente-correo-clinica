"""LOPDP erasure endpoint (S39, D36)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status

from clinic_email_agent.adapters.api.deps import (
    csrf_guard,
    get_container,
    problem,
    require_roles,
)
from clinic_email_agent.adapters.api.schemas import EraseOut
from clinic_email_agent.adapters.container import Container
from clinic_email_agent.application.services.audit import AuditService
from clinic_email_agent.application.services.privacy import PrivacyService
from clinic_email_agent.domain.enums import Role

router = APIRouter(tags=["privacy"], dependencies=[Depends(csrf_guard)])


@router.post("/privacy/erase/{patient_id}", response_model=EraseOut)
def erase_patient(
    patient_id: str,
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(Role.ADMIN)),
) -> EraseOut:
    """Anonymise P1–P3, delete raw mail and append a tombstone (admin only)."""
    if container.patients.by_id(patient_id) is None:
        raise problem(
            status.HTTP_404_NOT_FOUND,
            title="Patient not found",
            code="patient_not_found",
            detail=patient_id,
        )
    service = PrivacyService(
        container.patients,
        container.messages,
        container.raw,
        AuditService(container.audit, container.clock),
        container.clock,
    )
    result = service.erase(patient_id)
    return EraseOut(
        patient_id=result.patient_id,
        messages_anonymised=result.messages_anonymised,
        raw_files_deleted=result.raw_files_deleted,
    )


__all__ = ["router"]
