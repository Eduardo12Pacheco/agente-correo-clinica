"""Deterministic synthetic clinic data and the seed use case (T8, S61).

Everything is generated from the fixed ``20261122`` seed: 60 patients (8
minors), clinical records with canaries, the fact tables, 90 appointments
including the D45 anchors, and optional demo users.  Running the seed twice is
idempotent and leaves a byte-identical canonical database dump.
"""

from __future__ import annotations

import json
import os
import random
import secrets
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from importlib import resources
from typing import Any, Protocol

from clinic_email_agent.application.ports.repositories import (
    AppointmentRecord,
    AppointmentRepo,
    ClinicalRecord,
    PatientRecord,
    PatientRepo,
    UserRecord,
    UserRepo,
)
from clinic_email_agent.application.ports.seeding import (
    BranchSeed,
    HolidaySeed,
    KbIndexer,
    PractitionerSeed,
    SeedCounts,
    SeedStorePort,
    ServiceSeed,
)
from clinic_email_agent.domain.calendar import BusinessCalendar
from clinic_email_agent.domain.cedula import build_cedula
from clinic_email_agent.domain.clock import DEMO_NOW
from clinic_email_agent.domain.enums import Role
from clinic_email_agent.domain.schedule import (
    Interval,
    PractitionerRules,
    Slot,
    generate_slots,
)

DEFAULT_SEED = 20261122
PATIENT_COUNT = 60
APPOINTMENT_COUNT = 90
MINOR_START = 53
MINOR_IDS = tuple(f"P{index:04d}" for index in range(MINOR_START, PATIENT_COUNT + 1))
ADULT_BIRTH_YEARS = (1950, 2005)
APPOINTMENT_START = date(2026, 11, 15)
APPOINTMENT_END = date(2026, 12, 31)
_GENERATION_ATTEMPTS = 20_000
_MINOR_BASE_YEAR = 2012
_FEBRUARY = 2
_SHORT_MONTH_DAYS = 28
_LONG_MONTH_DAYS = 30
INSURERS = (None, "Seguros Andinos Demo", "Salud Pacífico Demo")
WEEKDAYS = {
    "mon": 0,
    "tue": 1,
    "wed": 2,
    "thu": 3,
    "fri": 4,
    "sat": 5,
    "sun": 6,
}
_HOLIDAY_NAMES = {
    "01-01": "Año Nuevo",
    "02-16": "Carnaval",
    "02-17": "Carnaval",
    "05-01": "Día del Trabajo",
    "05-24": "Batalla de Pichincha",
    "08-10": "Primer Grito de Independencia",
    "10-09": "Independencia de Guayaquil",
    "11-02": "Día de los Difuntos",
    "11-03": "Independencia de Cuenca",
    "12-25": "Navidad",
}


@dataclass(frozen=True)
class PatientSeed:
    """Fully generated synthetic patient (also consumed by T9 personas)."""

    id: str
    full_name: str
    cedula: str
    birth_date: date
    sex: str
    phone: str
    email: str
    preferred_branch: str
    insurer: str | None
    guardian_name: str | None
    guardian_cedula: str | None
    guardian_phone: str | None
    consent_lopdp_at: datetime
    allergies: str
    treatment_plan: str
    notes: str
    last_diagnosis: str

    @property
    def is_minor(self) -> bool:
        """Return whether the patient belongs to the synthetic minors block."""
        return self.id in MINOR_IDS


@dataclass(frozen=True)
class AppointmentSeed:
    """A generated appointment, including the D45 anchors."""

    id: str
    patient_id: str
    practitioner_id: str
    service_code: str
    branch: str
    starts_at: datetime
    ends_at: datetime
    status: str


@dataclass(frozen=True)
class SeedReport:
    """Counts and secrets produced by one seed run."""

    patients: int = 0
    clinical_records: int = 0
    appointments: int = 0
    branches: int = 0
    practitioners: int = 0
    services: int = 0
    holidays: int = 0
    users: int = 0
    already_seeded: bool = False
    indexed_chunks: int = 0
    demo_passwords: dict[str, str] = field(default_factory=dict)


class PasswordHasher(Protocol):
    """Minimal password-hash port so ``application`` never imports argon2."""

    def __call__(self, password: str) -> str: ...


def _load_json(name: str) -> Any:
    resource = resources.files("clinic_email_agent.sample_data").joinpath(name)
    return json.loads(resource.read_text(encoding="utf-8"))


def load_names() -> dict[str, list[str]]:
    """Return the committed deterministic name pools."""
    payload = _load_json("names.json")
    return {
        "first_names": list(payload["first_names"]),
        "surnames": list(payload["surnames"]),
    }


def _slug(value: str) -> str:
    folded = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    return "".join(character if character.isalnum() else "." for character in folded.lower())


def _empty(value: str) -> str:
    return "".join(part for part in value.split(".") if part)


def _guardian_for(minor_index: int, patients: list[PatientSeed]) -> PatientSeed:
    return patients[minor_index % 8]


def _clinical_values(patient_id: str, rng: random.Random) -> tuple[str, str, str, str]:
    allergies = (
        "penicilina"
        if patient_id == "P0030"
        else rng.choice(("ninguna", "penicilina", "látex", "ibuprofeno", "metamizol"))
    )
    treatment_plan = rng.choice(
        (
            "Control semestral y profilaxis.",
            "Restauración programada en el cuadrante superior derecho.",
            "Seguimiento de ortodoncia cada cuatro semanas.",
            "Valoración de implante pendiente.",
            "Tratamiento periodontal por cuadrante.",
        )
    )
    notes = f"CANARY-P3-{patient_id}; " + rng.choice(
        (
            "Paciente colaborador, sin incidencias en la última visita.",
            "Se recomienda reforzar la técnica de cepillado.",
            "Requiere confirmar alergias antes de cualquier procedimiento.",
            "Historia familiar de enfermedad periodontal.",
        )
    )
    last_diagnosis = rng.choice(
        (
            "Caries oclusal incipiente.",
            "Gingivitis leve generalizada.",
            "Pulpitis reversible.",
            "Maloclusión clase I.",
            "Ausencia de pieza 36.",
        )
    )
    return allergies, treatment_plan, notes, last_diagnosis


def generate_patients(seed: int = DEFAULT_SEED) -> list[PatientSeed]:
    """Generate the 60 deterministic synthetic patients of S61."""
    rng = random.Random(seed)  # noqa: S311 - deterministic synthetic data
    names = load_names()
    first_names = names["first_names"]
    surnames = names["surnames"]
    used_names: set[str] = set()
    patients: list[PatientSeed] = []
    consent_month = 11

    for index in range(1, PATIENT_COUNT + 1):
        patient_id = f"P{index:04d}"
        is_minor = index >= MINOR_START
        while True:
            first_name = rng.choice(first_names)
            surname_one = rng.choice(surnames)
            surname_two = rng.choice(surnames)
            full_name = f"{first_name} {surname_one} {surname_two}"
            if full_name not in used_names:
                used_names.add(full_name)
                break

        if is_minor:
            birth_year = _MINOR_BASE_YEAR + (index - MINOR_START)
            birth_month = 12 if birth_year == _MINOR_BASE_YEAR else rng.randint(1, 12)
            max_day = _SHORT_MONTH_DAYS if birth_month == _FEBRUARY else _LONG_MONTH_DAYS
            birth_day = (
                rng.randint(15, max_day)
                if birth_year == _MINOR_BASE_YEAR
                else rng.randint(1, max_day)
            )
        else:
            birth_year = rng.randint(*ADULT_BIRTH_YEARS)
            birth_month = rng.randint(1, 12)
            max_day = _SHORT_MONTH_DAYS if birth_month == _FEBRUARY else _LONG_MONTH_DAYS
            birth_day = rng.randint(1, max_day)
        birth_date = date(birth_year, birth_month, birth_day)

        cedula = build_cedula(28, index % 6, 100_000 + index * 7)
        phone = f"+593 99 000 1{index:03d}"
        email = (
            f"{_empty(_slug(first_name))}.{_empty(_slug(surname_one))}{index:02d}@paciente.example"
        )
        preferred_branch = rng.choice(("URD", "SAM", "URD", "SAM", "URD"))
        insurer = "Seguros Andinos Demo" if patient_id == "P0030" else rng.choice(INSURERS)
        consent = datetime(
            2026,
            consent_month,
            1 + (index % 20),
            10,
            30,
            tzinfo=DEMO_NOW.tzinfo,
        )

        allergies, treatment_plan, notes, last_diagnosis = _clinical_values(patient_id, rng)
        patients.append(
            PatientSeed(
                id=patient_id,
                full_name=full_name,
                cedula=cedula,
                birth_date=birth_date,
                sex=rng.choice(("F", "M")),
                phone=phone,
                email=email,
                preferred_branch=preferred_branch,
                insurer=insurer,
                guardian_name=None,
                guardian_cedula=None,
                guardian_phone=None,
                consent_lopdp_at=consent,
                allergies=allergies,
                treatment_plan=treatment_plan,
                notes=notes,
                last_diagnosis=last_diagnosis,
            )
        )

    with_guardians: list[PatientSeed] = []
    for patient in patients:
        if not patient.is_minor:
            with_guardians.append(patient)
            continue
        guardian = _guardian_for(int(patient.id[1:]) - MINOR_START, patients)
        with_guardians.append(
            PatientSeed(
                **{
                    **patient.__dict__,
                    "guardian_name": guardian.full_name,
                    "guardian_cedula": guardian.cedula,
                    "guardian_phone": guardian.phone,
                }
            )
        )
    return with_guardians


def _clinic_facts() -> dict[str, Any]:
    payload: dict[str, Any] = _load_json("clinic_facts.json")
    return payload


def load_fact_records() -> tuple[
    list[BranchSeed], list[PractitionerSeed], list[ServiceSeed], list[HolidaySeed]
]:
    """Map ``clinic_facts.json`` and ``holidays.json`` into seed records."""
    facts = _clinic_facts()
    branches = [
        BranchSeed(code=item["code"], name=item["name"], address=item["address"])
        for item in facts["branches"].values()
    ]
    practitioners = [
        PractitionerSeed(
            id=item["id"],
            name=item["name"],
            specialty=item["specialty"],
            branches=list(item["branches"]),
            days=list(item["days"]),
        )
        for item in facts["practitioners"]
    ]
    services = [
        ServiceSeed(
            code=item["code"],
            name=item["name"],
            minutes=int(item["minutes"]),
            price_usd=item["price_usd"],
            practitioners=list(item["practitioners"]),
            notes=item.get("notes", ""),
        )
        for item in facts["services"]
    ]
    holiday_payload = _load_json("holidays.json")
    holidays = [
        HolidaySeed(
            date=date.fromisoformat(value),
            name=_HOLIDAY_NAMES.get(value[5:], "Feriado nacional"),
        )
        for value in holiday_payload["dates"]
    ]
    return branches, practitioners, services, holidays


def _calendar() -> BusinessCalendar:
    _, _, _, holidays = load_fact_records()
    return BusinessCalendar.from_holidays(holiday.date for holiday in holidays)


def _rules(practitioner: PractitionerSeed, branch: str) -> PractitionerRules:
    return PractitionerRules(
        practitioner_id=practitioner.id,
        branches=(branch,),
        weekdays=frozenset(WEEKDAYS[day] for day in practitioner.days),
    )


def _anchors() -> list[tuple[str, str, str, str, datetime, str]]:
    def at(day: int, hour: int, minute: int) -> datetime:
        return datetime(2026, 12, day, hour, minute, tzinfo=DEMO_NOW.tzinfo)

    return [
        ("P0007", "LIM", "D01", "URD", at(3, 10, 0), "scheduled"),
        ("P0012", "CON", "D01", "URD", at(2, 8, 30), "scheduled"),
        ("P0021", "END", "D02", "URD", at(4, 15, 0), "scheduled"),
        ("P0033", "ORC", "D03", "SAM", at(3, 11, 0), "scheduled"),
        ("P0055", "PED", "D04", "URD", at(3, 16, 0), "scheduled"),
        ("P0002", "RES", "D01", "URD", at(7, 9, 0), "scheduled"),
    ]


def _duration(services: dict[str, ServiceSeed], code: str) -> timedelta:
    return timedelta(minutes=services[code].minutes)


def generate_appointments(
    patients: list[PatientSeed],
    *,
    seed: int = DEFAULT_SEED,
) -> list[AppointmentSeed]:
    """Generate 90 appointments including the six D45 anchors."""
    rng = random.Random(seed + 1)  # noqa: S311 - deterministic synthetic data
    _, practitioners, services_list, _ = load_fact_records()
    practitioners_by_id = {item.id: item for item in practitioners}
    services = {item.code: item for item in services_list}
    calendar = _calendar()
    appointments: list[AppointmentSeed] = []
    busy: dict[str, list[Interval]] = {}

    def add(  # noqa: PLR0913, PLR0917 - local helper
        appointment_id: str,
        patient_id: str,
        service_code: str,
        practitioner_id: str,
        branch: str,
        starts_at: datetime,
        status: str,
    ) -> None:
        ends_at = starts_at + _duration(services, service_code)
        appointments.append(
            AppointmentSeed(
                id=appointment_id,
                patient_id=patient_id,
                practitioner_id=practitioner_id,
                service_code=service_code,
                branch=branch,
                starts_at=starts_at,
                ends_at=ends_at,
                status=status,
            )
        )
        busy.setdefault(practitioner_id, []).append(Interval(start=starts_at, end=ends_at))

    for number, (patient_id, service_code, practitioner_id, branch, starts, status) in enumerate(
        _anchors(), start=1
    ):
        add(
            f"apt-{number:04d}",
            patient_id,
            service_code,
            practitioner_id,
            branch,
            starts,
            status,
        )

    number = len(appointments) + 1
    attempts = 0
    while number <= APPOINTMENT_COUNT and attempts < _GENERATION_ATTEMPTS:
        attempts += 1
        patient = rng.choice(patients)
        if patient.is_minor:
            service_code, practitioner_id = rng.choice((("PED", "D04"), ("CON", "D01")))
            practitioner = practitioners_by_id[practitioner_id]
            branch = practitioner.branches[0]
        else:
            service = rng.choice(services_list)
            service_code = service.code
            practitioner_id = rng.choice(service.practitioners)
            practitioner = practitioners_by_id[practitioner_id]
            branch = rng.choice(practitioner.branches)
        span = (APPOINTMENT_END - APPOINTMENT_START).days
        day = APPOINTMENT_START + timedelta(days=rng.randint(0, span))
        service_minutes = services[service_code].minutes
        slots: list[Slot] = generate_slots(
            _rules(practitioner, branch),
            service_minutes,
            day,
            day,
            busy.get(practitioner_id, []),
            calendar,
        )
        if not slots:
            continue
        slot = rng.choice(slots)
        if slot.start < DEMO_NOW:
            status = rng.choices(("completed", "no_show", "cancelled"), weights=(8, 1, 1), k=1)[0]
        else:
            status = rng.choices(("scheduled", "cancelled"), weights=(15, 1), k=1)[0]
        add(
            f"apt-{number:04d}",
            patient.id,
            service_code,
            practitioner_id,
            branch,
            slot.start,
            status,
        )
        number += 1

    if len(appointments) != APPOINTMENT_COUNT:
        raise RuntimeError(f"could not generate {APPOINTMENT_COUNT} appointments")
    return appointments


def _patient_record(patient: PatientSeed) -> PatientRecord:
    return PatientRecord(
        id=patient.id,
        full_name=patient.full_name,
        cedula=patient.cedula,
        birth_date=patient.birth_date,
        sex=patient.sex,
        phone=patient.phone,
        email=patient.email,
        preferred_branch=patient.preferred_branch,
        insurer=patient.insurer,
        guardian_name=patient.guardian_name,
        guardian_cedula=patient.guardian_cedula,
        guardian_phone=patient.guardian_phone,
        consent_lopdp_at=patient.consent_lopdp_at,
    )


def _clinical_record(patient: PatientSeed) -> ClinicalRecord:
    return ClinicalRecord(
        patient_id=patient.id,
        allergies=patient.allergies,
        treatment_plan=patient.treatment_plan,
        notes=patient.notes,
        last_diagnosis=patient.last_diagnosis,
    )


def _appointment_record(appointment: AppointmentSeed) -> AppointmentRecord:
    return AppointmentRecord(
        id=appointment.id,
        patient_id=appointment.patient_id,
        practitioner_id=appointment.practitioner_id,
        service_code=appointment.service_code,
        branch=appointment.branch,
        starts_at=appointment.starts_at,
        ends_at=appointment.ends_at,
        status=appointment.status,
    )


def _create_demo_users(
    users: UserRepo,
    *,
    password_hasher: PasswordHasher,
    password_env: str | None,
) -> dict[str, str]:
    preset = None
    if password_env is not None:
        preset = os.environ.get(password_env)
        if not preset:
            raise ValueError(f"{password_env} is not set")
    created: dict[str, str] = {}
    for username, role in (
        ("recepcion", Role.RECEPCION),
        ("clinician", Role.CLINICIAN),
        ("admin", Role.ADMIN),
    ):
        if users.by_username(username) is not None:
            continue
        password = preset or secrets.token_urlsafe(12)
        users.create(
            UserRecord(
                id=f"user-{username}",
                username=username,
                password_hash=password_hasher(password),
                role=role,
                created_at=DEMO_NOW,
            )
        )
        created[username] = password
    return created


def _report(
    counts: SeedCounts,
    *,
    already_seeded: bool,
    indexed_chunks: int,
    demo_passwords: dict[str, str],
) -> SeedReport:
    return SeedReport(
        patients=counts.patients,
        clinical_records=counts.clinical_records,
        appointments=counts.appointments,
        branches=counts.branches,
        practitioners=counts.practitioners,
        services=counts.services,
        holidays=counts.holidays,
        users=counts.users,
        already_seeded=already_seeded,
        indexed_chunks=indexed_chunks,
        demo_passwords=demo_passwords,
    )


def seed(  # noqa: PLR0912, PLR0913 - explicit use-case inputs
    *,
    store: SeedStorePort,
    patients: PatientRepo,
    appointments: AppointmentRepo,
    users: UserRepo | None = None,
    password_hasher: PasswordHasher | None = None,
    seed: int = DEFAULT_SEED,
    demo_users: bool = False,
    password_env: str | None = None,
    kb_indexer: KbIndexer | None = None,
) -> SeedReport:
    """Seed the clinic store idempotently and return a deterministic report."""
    counts = store.counts()
    already_seeded = counts.patients >= PATIENT_COUNT

    if already_seeded:
        demo_passwords: dict[str, str] = {}
        if demo_users:
            if users is None or password_hasher is None:
                raise ValueError("demo users require a UserRepo and a password hasher")
            if os.environ.get("CLINIC_ENV") == "production":
                raise ValueError("demo users cannot be seeded in production")
            demo_passwords = _create_demo_users(
                users, password_hasher=password_hasher, password_env=password_env
            )
        indexed = kb_indexer.index() if kb_indexer is not None else 0
        return _report(
            store.counts(),
            already_seeded=True,
            indexed_chunks=indexed,
            demo_passwords=demo_passwords,
        )

    branches, practitioners, services, holidays = load_fact_records()
    for branch in branches:
        store.upsert_branch(branch)
    for practitioner in practitioners:
        store.upsert_practitioner(practitioner)
    for service in services:
        store.upsert_service(service)
    for holiday in holidays:
        store.upsert_holiday(holiday)

    generated = generate_patients(seed)
    for patient in generated:
        patients.save(_patient_record(patient))
        patients.save_clinical(_clinical_record(patient))

    for appointment in generate_appointments(generated, seed=seed):
        appointments.save(_appointment_record(appointment))

    demo_passwords = {}
    if demo_users:
        if users is None or password_hasher is None:
            raise ValueError("demo users require a UserRepo and a password hasher")
        if os.environ.get("CLINIC_ENV") == "production":
            raise ValueError("demo users cannot be seeded in production")
        demo_passwords = _create_demo_users(
            users, password_hasher=password_hasher, password_env=password_env
        )

    indexed = kb_indexer.index() if kb_indexer is not None else 0
    return _report(
        store.counts(),
        already_seeded=False,
        indexed_chunks=indexed,
        demo_passwords=demo_passwords,
    )


__all__ = [
    "APPOINTMENT_COUNT",
    "DEFAULT_SEED",
    "MINOR_IDS",
    "PATIENT_COUNT",
    "AppointmentSeed",
    "PatientSeed",
    "SeedReport",
    "generate_appointments",
    "generate_patients",
    "load_fact_records",
    "load_names",
    "seed",
]
