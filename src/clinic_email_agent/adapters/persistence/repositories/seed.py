"""SQLAlchemy implementation of the seed fact-store port (T8)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from clinic_email_agent.adapters.persistence.models import (
    AppointmentRow,
    BranchRow,
    ClinicalRecordRow,
    HolidayRow,
    PatientRow,
    PractitionerRow,
    ServiceRow,
    UserRow,
)
from clinic_email_agent.application.ports.seeding import (
    BranchSeed,
    HolidaySeed,
    PractitionerSeed,
    SeedCounts,
    ServiceSeed,
)


class SqlSeedStore:
    """Write the P0 fact tables and count the seeded business data."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def _count(self, session: Session, model: type[object]) -> int:
        return int(session.scalar(select(func.count()).select_from(model)) or 0)

    def counts(self) -> SeedCounts:
        with self._sessions() as session:
            return SeedCounts(
                patients=self._count(session, PatientRow),
                clinical_records=self._count(session, ClinicalRecordRow),
                appointments=self._count(session, AppointmentRow),
                branches=self._count(session, BranchRow),
                practitioners=self._count(session, PractitionerRow),
                services=self._count(session, ServiceRow),
                holidays=self._count(session, HolidayRow),
                users=self._count(session, UserRow),
            )

    def upsert_branch(self, branch: BranchSeed) -> None:
        with self._sessions() as session:
            row = session.get(BranchRow, branch.code)
            if row is None:
                row = BranchRow(code=branch.code)
                session.add(row)
            row.name = branch.name
            row.address = branch.address
            session.commit()

    def upsert_practitioner(self, practitioner: PractitionerSeed) -> None:
        with self._sessions() as session:
            row = session.get(PractitionerRow, practitioner.id)
            if row is None:
                row = PractitionerRow(id=practitioner.id)
                session.add(row)
            row.name = practitioner.name
            row.specialty = practitioner.specialty
            row.branches_json = list(practitioner.branches)
            row.days_json = list(practitioner.days)
            session.commit()

    def upsert_service(self, service: ServiceSeed) -> None:
        with self._sessions() as session:
            row = session.get(ServiceRow, service.code)
            if row is None:
                row = ServiceRow(code=service.code)
                session.add(row)
            row.name = service.name
            row.minutes = service.minutes
            row.price_usd = service.price_usd
            row.practitioners_json = list(service.practitioners)
            row.notes = service.notes
            session.commit()

    def upsert_holiday(self, holiday: HolidaySeed) -> None:
        with self._sessions() as session:
            row = session.get(HolidayRow, holiday.date)
            if row is None:
                row = HolidayRow(date=holiday.date)
                session.add(row)
            row.name = holiday.name
            session.commit()


__all__ = ["SqlSeedStore"]
