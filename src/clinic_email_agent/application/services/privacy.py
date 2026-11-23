"""LOPDP erasure use case: anonymise P1-P3, delete raw mail, keep the chain (S39)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from clinic_email_agent.application.ports.rawstore import RawStorePort
from clinic_email_agent.application.ports.repositories import MessageRepo, PatientRepo
from clinic_email_agent.application.services.audit import AuditService
from clinic_email_agent.domain.clock import Clock


@dataclass(frozen=True, slots=True)
class EraseResult:
    """Summary returned by ``clinic-mail privacy erase``."""

    patient_id: str
    messages_anonymised: int
    raw_files_deleted: int


class PrivacyService:
    """Anonymise a patient and prove the audit chain survives the erasure."""

    def __init__(
        self,
        patients: PatientRepo,
        messages: MessageRepo,
        raw_store: RawStorePort,
        audit: AuditService,
        clock: Clock,
    ) -> None:
        self._patients = patients
        self._messages = messages
        self._raw_store = raw_store
        self._audit = audit
        self._clock = clock

    def erase(self, patient_id: str) -> EraseResult:
        patient = self._patients.by_id(patient_id)
        if patient is None:
            raise KeyError(patient_id)
        message_count = self._messages.count_for_patient(patient_id)
        raw_hashes = self._messages.raw_hashes_for_patient(patient_id)
        replacement = f"erased-{patient_id}@invalid.example"
        changed_hashes = self._messages.anonymise_patient_mail(
            patient_id, replacement_email=replacement
        )
        self._patients.erase(patient_id, now=self._clock.now())
        deleted = 0
        for digest in sorted(set(raw_hashes) | set(changed_hashes)):
            if self._raw_store.exists(digest):
                self._raw_store.delete(digest)
                deleted += 1
        patient_hash = hashlib.sha256(patient_id.encode()).hexdigest()
        self._audit.append(
            "privacy",
            "privacy.erased",
            "patient",
            patient_hash,
            {
                "patient_hash": patient_hash,
                "messages_anonymised": message_count,
                "raw_files_deleted": deleted,
            },
        )
        return EraseResult(
            patient_id=patient_id,
            messages_anonymised=message_count,
            raw_files_deleted=deleted,
        )
