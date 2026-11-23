"""Entity extraction relative to the injected clock (S25, T5).

The catalogue is supplied by the caller (loaded from ``clinic_facts.json`` in
the application layer), so the domain stays pure and never reads files.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from clinic_email_agent.domain.cedula import mask_cedula, validate_cedula
from clinic_email_agent.domain.dates_es import parse_birth_dates, parse_dates_es, parse_times_es
from clinic_email_agent.domain.models import Entities
from clinic_email_agent.domain.textfold import fold_text

__all__ = ["ClinicCatalogue", "PractitionerEntry", "ServiceEntry", "extract_entities"]

_CEDULA_RE = re.compile(r"(?<!\d)(?:\d[\s\-.]*){9}\d(?!\d)")
_SEPARATOR_RE = re.compile(r"[\s\-.]")

_SERVICE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("BLA", re.compile(r"blanqueamiento|blanquear")),
    ("ORC", re.compile(r"ortodoncia|brackets|frenillos")),
    ("END", re.compile(r"endodoncia|tratamiento de conducto|conducto")),
    ("EXT", re.compile(r"extraccion|extraer|sacar (?:la )?muela")),
    ("LIM", re.compile(r"limpieza|profilaxis")),
    ("RES", re.compile(r"resina|empaste|calza")),
    ("PER", re.compile(r"periodoncia|encias")),
    ("IMV", re.compile(r"implante")),
    ("PED", re.compile(r"odontopediatr|nin[oa]|hij[oa] pequen")),
    ("CON", re.compile(r"consulta|valoracion|revision|chequeo")),
)

_MOLAR_RE = re.compile(r"molar|multirradicular|muela")
_ORTHODONTIC_CONTROL_RE = re.compile(r"control")

_BRANCH_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("URD", re.compile(r"urdesa")),
    ("SAM", re.compile(r"samborondon")),
)

_PRACTITIONER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("D01", re.compile(r"mendoza")),
    ("D02", re.compile(r"salazar")),
    ("D03", re.compile(r"rivas")),
    ("D04", re.compile(r"cevallos")),
    ("D05", re.compile(r"paredes")),
)

_CONSENT_RE = re.compile(
    r"acepto (?:el )?tratamiento de (?:mis )?datos|autorizo.{0,80}datos personales"
)
_REGISTRATION_RE = re.compile(r"soy paciente nuev[oa]|primera vez|quiero registrarme|registrarme")


class ServiceEntry(BaseModel):
    """One service of the public catalogue."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str
    name: str


class PractitionerEntry(BaseModel):
    """One practitioner of the public catalogue."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    name: str
    specialty: str = ""


class ClinicCatalogue(BaseModel):
    """Services, practitioners and branches available for entity matching."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    services: list[ServiceEntry]
    practitioners: list[PractitionerEntry]
    branch_codes: list[str]

    @classmethod
    def from_facts(cls, facts: dict[str, Any]) -> ClinicCatalogue:
        """Build the catalogue from the bundled ``clinic_facts.json`` mapping."""
        services = [
            ServiceEntry(code=str(item["code"]), name=str(item["name"]))
            for item in facts.get("services", [])
        ]
        practitioners = [
            PractitionerEntry(
                id=str(item["id"]),
                name=str(item["name"]),
                specialty=str(item.get("specialty", "")),
            )
            for item in facts.get("practitioners", [])
        ]
        branch_codes = [str(code) for code in facts.get("branches", {})]
        return cls(
            services=services,
            practitioners=practitioners,
            branch_codes=branch_codes,
        )

    @property
    def service_codes(self) -> list[str]:
        return [item.code for item in self.services]


def _masked_cedulas(text: str, *, synthetic_allowed: bool) -> list[str]:
    found: list[str] = []
    for match in _CEDULA_RE.finditer(text):
        digits = _SEPARATOR_RE.sub("", match.group(0))
        if validate_cedula(digits, synthetic_allowed=synthetic_allowed):
            masked = mask_cedula(digits)
            if masked not in found:
                found.append(masked)
    return found


def _service_codes(folded: str, catalogue: ClinicCatalogue) -> list[str]:
    detected: set[str] = set()
    for code, pattern in _SERVICE_PATTERNS:
        if pattern.search(folded) is None:
            continue
        if code == "END":
            detected.add("ENM" if _MOLAR_RE.search(folded) else "END")
        elif code == "ORC":
            detected.add("ORC" if _ORTHODONTIC_CONTROL_RE.search(folded) else "ORV")
        else:
            detected.add(code)
    return [code for code in catalogue.service_codes if code in detected]


def _earliest_branch(folded: str, catalogue: ClinicCatalogue) -> str | None:
    best: tuple[int, str] | None = None
    for code, pattern in _BRANCH_PATTERNS:
        if code not in catalogue.branch_codes:
            continue
        match = pattern.search(folded)
        if match is not None and (best is None or match.start() < best[0]):
            best = (match.start(), code)
    return best[1] if best is not None else None


def _earliest_practitioner(folded: str, catalogue: ClinicCatalogue) -> str | None:
    known = {item.id for item in catalogue.practitioners}
    best: tuple[int, str] | None = None
    for code, pattern in _PRACTITIONER_PATTERNS:
        if code not in known:
            continue
        match = pattern.search(folded)
        if match is not None and (best is None or match.start() < best[0]):
            best = (match.start(), code)
    return best[1] if best is not None else None


def _dedupe[T](values: list[T]) -> list[T]:
    result: list[T] = []
    for value in values:
        if value not in result:
            result.append(value)
    return result


def extract_entities(
    text: str,
    now: datetime,
    catalogue: ClinicCatalogue,
    *,
    synthetic_allowed: bool = True,
) -> Entities:
    """Extract dates, times, identity factors, services and requested actions."""
    folded = fold_text(text)
    parsed_dates = parse_dates_es(text, now)
    birth_dates = parse_birth_dates(text, now.date())
    dates = _dedupe([item.date for item in parsed_dates if item.date not in birth_dates])
    times = _dedupe([item.time for item in parse_times_es(text)])
    return Entities(
        dates=dates,
        times=times,
        cedulas=_masked_cedulas(text, synthetic_allowed=synthetic_allowed),
        birth_dates=birth_dates,
        service_codes=_service_codes(folded, catalogue),
        branch=_earliest_branch(folded, catalogue),
        practitioner=_earliest_practitioner(folded, catalogue),
        consent_lopdp=_CONSENT_RE.search(folded) is not None,
        wants_registration=_REGISTRATION_RE.search(folded) is not None,
    )
