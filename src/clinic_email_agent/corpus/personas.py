"""Personas for the corpus, derived from the deterministic seed generator (D44).

The corpus never hard-codes a synthetic cédula, birth date or email: every
persona comes from :func:`generate_patients` and therefore stays in sync with
``clinic-mail seed``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache

from clinic_email_agent.application.services.seeding import PatientSeed, generate_patients

_MONTHS_ES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


@dataclass(frozen=True)
class Persona:
    """One synthetic patient as used by the corpus."""

    patient_id: str
    full_name: str
    cedula: str
    birth_date: date
    email: str
    phone: str
    guardian_name: str | None
    guardian_cedula: str | None
    guardian_phone: str | None

    @property
    def mailbox(self) -> str:
        """``Nombre <correo>`` header value for the patient."""
        return f"{self.full_name} <{self.email}>"

    @property
    def birth_short(self) -> str:
        """``dd/mm/yyyy`` rendering of the birth date."""
        return self.birth_date.strftime("%d/%m/%Y")

    @property
    def birth_iso(self) -> str:
        """ISO rendering of the birth date."""
        return self.birth_date.isoformat()

    @property
    def birth_written(self) -> str:
        """Spanish written rendering, e.g. ``15 de marzo de 1990``."""
        return (
            f"{self.birth_date.day} de {_MONTHS_ES[self.birth_date.month - 1]} "
            f"de {self.birth_date.year}"
        )

    @property
    def birth_wrong_short(self) -> str:
        """Birth date shifted by one day (used by the failed-verification cases)."""
        shifted = self.birth_date + timedelta(days=1)
        return shifted.strftime("%d/%m/%Y")


def _to_persona(patient: PatientSeed) -> Persona:
    return Persona(
        patient_id=patient.id,
        full_name=patient.full_name,
        cedula=patient.cedula,
        birth_date=patient.birth_date,
        email=patient.email,
        phone=patient.phone,
        guardian_name=patient.guardian_name,
        guardian_cedula=patient.guardian_cedula,
        guardian_phone=patient.guardian_phone,
    )


@lru_cache(maxsize=1)
def _personas() -> dict[str, Persona]:
    return {patient.id: _to_persona(patient) for patient in generate_patients()}


def persona(patient_id: str) -> Persona:
    """Return one persona by patient id (``P0001``…``P0060``)."""
    try:
        return _personas()[patient_id]
    except KeyError as exc:
        raise KeyError(f"unknown synthetic patient: {patient_id}") from exc


__all__ = ["Persona", "persona"]
