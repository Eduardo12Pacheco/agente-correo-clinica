"""Ticket service tests: number allocation and SLA due dates (D21, D32)."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from clinic_email_agent.adapters.persistence import repositories
from clinic_email_agent.adapters.persistence.db import open_engine, run_migrations, session_factory
from clinic_email_agent.application.services.tickets import TicketService
from clinic_email_agent.domain.calendar import BusinessCalendar
from clinic_email_agent.domain.clock import FixedClock
from clinic_email_agent.domain.enums import Priority, TicketKind

TZ = ZoneInfo("America/Guayaquil")


def _calendar() -> BusinessCalendar:
    return BusinessCalendar.from_holidays({})


def _service(
    tmp_path: Path, now: datetime
) -> tuple[TicketService, repositories.SqlTicketRepo, object]:
    engine = open_engine(tmp_path / "tickets.sqlite")
    run_migrations(engine)
    repo = repositories.SqlTicketRepo(session_factory(engine), engine)
    service = TicketService(repo, FixedClock(now), _calendar())
    return service, repo, engine


def test_general_ticket_uses_business_hours(tmp_path: Path) -> None:
    now = datetime(2026, 12, 1, 18, 0, tzinfo=TZ)  # Tuesday, one hour before closing
    service, repo, engine = _service(tmp_path, now)
    ticket = service.open_for_thread("t1")
    assert ticket.number == "CEI-2026-000001"
    assert ticket.kind == TicketKind.GENERAL
    assert ticket.priority == Priority.NORMAL
    assert ticket.sla_due_at == datetime(2026, 12, 2, 9, 0, tzinfo=TZ)
    assert repo.by_number(ticket.number).id == ticket.id
    engine.dispose()


def test_emergency_ticket_uses_wall_clock(tmp_path: Path) -> None:
    now = datetime(2026, 12, 5, 12, 30, tzinfo=TZ)  # Saturday
    service, _repo, engine = _service(tmp_path, now)
    ticket = service.open_for_thread("t1", kind=TicketKind.EMERGENCY, priority=Priority.URGENT)
    assert ticket.kind == TicketKind.EMERGENCY
    assert ticket.priority == Priority.URGENT
    assert ticket.sla_due_at == now + timedelta(minutes=15)
    engine.dispose()


def test_numbers_are_gap_free_per_year(tmp_path: Path) -> None:
    now = datetime(2026, 12, 31, 10, 0, tzinfo=TZ)
    service, _repo, engine = _service(tmp_path, now)
    first = service.open_for_thread("t1")
    second = service.open_for_thread("t2")
    assert (first.number, second.number) == ("CEI-2026-000001", "CEI-2026-000002")
    engine.dispose()


def test_ticket_carries_thread_and_assignee(tmp_path: Path) -> None:
    now = datetime(2026, 12, 1, 9, 0, tzinfo=TZ)
    service, _repo, engine = _service(tmp_path, now)
    ticket = service.open_for_thread("t1", kind=TicketKind.COMPLAINT, assignee_id="u1")
    assert ticket.thread_id == "t1"
    assert ticket.assignee_id == "u1"
    assert ticket.priority == Priority.HIGH
    engine.dispose()
