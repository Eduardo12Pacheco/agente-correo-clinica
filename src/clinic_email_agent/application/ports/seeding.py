"""Ports used by the synthetic seed service (T8, S61).

Fact tables (branches, practitioners, services, holidays) have no business
repository yet, so the seed service talks to a narrow writer port whose
SQLAlchemy implementation lives inside ``adapters/persistence``.  This keeps
``application`` free of SQLAlchemy while letting the CLI reuse the exact same
service that the tests exercise.
"""

from __future__ import annotations

from datetime import date
from typing import Protocol

from pydantic import BaseModel, ConfigDict


class SeedRecord(BaseModel):
    """Immutable record exchanged with the seed store."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class BranchSeed(SeedRecord):
    code: str
    name: str
    address: str


class PractitionerSeed(SeedRecord):
    id: str
    name: str
    specialty: str
    branches: list[str]
    days: list[str]


class ServiceSeed(SeedRecord):
    code: str
    name: str
    minutes: int
    price_usd: str
    practitioners: list[str]
    notes: str = ""


class HolidaySeed(SeedRecord):
    date: date
    name: str


class SeedCounts(SeedRecord):
    patients: int = 0
    clinical_records: int = 0
    appointments: int = 0
    branches: int = 0
    practitioners: int = 0
    services: int = 0
    holidays: int = 0
    users: int = 0


class SeedStorePort(Protocol):
    """Fact-table writer plus counts used to decide whether the seed ran."""

    def counts(self) -> SeedCounts: ...

    def upsert_branch(self, branch: BranchSeed) -> None: ...

    def upsert_practitioner(self, practitioner: PractitionerSeed) -> None: ...

    def upsert_service(self, service: ServiceSeed) -> None: ...

    def upsert_holiday(self, holiday: HolidaySeed) -> None: ...


class KbIndexer(Protocol):
    """Hook implemented by the RAG indexer in T11."""

    def index(self) -> int: ...


__all__ = [
    "BranchSeed",
    "HolidaySeed",
    "KbIndexer",
    "PractitionerSeed",
    "SeedCounts",
    "SeedRecord",
    "SeedStorePort",
    "ServiceSeed",
]
