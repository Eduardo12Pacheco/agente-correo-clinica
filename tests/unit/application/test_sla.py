"""SLA refresh service: business/emergency timers and one-shot transitions (S37)."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from clinic_email_agent.application.ports.repositories import TicketRecord, TicketRepo
from clinic_email_agent.application.services.audit import AuditService
from clinic_email_agent.application.services.sla import SlaService
from clinic_email_agent.domain.calendar import BusinessCalendar
from clinic_email_agent.domain.clock import CLINIC_TZ, FixedClock
from clinic_email_agent.domain.enums import Priority, SlaState, TicketKind
from tests.support.fakes import FakeAudit, FakeEventBus

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=CLINIC_TZ)


class FakeTicketRepo(TicketRepo):
    """Minimal in-memory ticket repo used by the SLA tests."""

    def __init__(self, tickets: list[TicketRecord]) -> None:
        self.tickets = {ticket.id: ticket for ticket in tickets}

    def allocate_number(self, year: int) -> int:  # pragma: no cover - not used
        raise NotImplementedError

    def create(self, ticket: TicketRecord) -> None:
        self.tickets[ticket.id] = ticket

    def by_number(self, number: str) -> TicketRecord | None:
        return next((item for item in self.tickets.values() if item.number == number), None)

    def get(self, ticket_id: str) -> TicketRecord | None:
        return self.tickets.get(ticket_id)

    def set_sla(self, ticket_id: str, due_at: datetime, state: SlaState) -> None:
        ticket = self.tickets[ticket_id]
        self.tickets[ticket_id] = ticket.model_copy(
            update={"sla_due_at": due_at, "sla_state": state}
        )

    def mark_first_response(self, ticket_id: str, at: datetime) -> None:
        ticket = self.tickets[ticket_id]
        self.tickets[ticket_id] = ticket.model_copy(update={"first_response_at": at})

    def list_open(self) -> list[TicketRecord]:
        return [ticket for ticket in self.tickets.values() if ticket.status == "open"]

    def open_for_thread(self, thread_id: str) -> TicketRecord | None:
        return next((item for item in self.tickets.values() if item.thread_id == thread_id), None)

    def reopen(self, ticket_id: str) -> None:
        ticket = self.tickets[ticket_id]
        self.tickets[ticket_id] = ticket.model_copy(update={"status": "open"})

    def set_classification(self, ticket_id: str, *, kind: TicketKind, priority: Priority) -> None:
        ticket = self.tickets[ticket_id]
        self.tickets[ticket_id] = ticket.model_copy(update={"kind": kind, "priority": priority})


def _calendar() -> BusinessCalendar:
    return BusinessCalendar()


def _ticket(
    *,
    number: str = "CEI-2026-000001",
    kind: TicketKind = TicketKind.GENERAL,
    created_at: datetime = NOW,
    due_at: datetime | None = None,
    state: SlaState = SlaState.ON_TIME,
    first_response_at: datetime | None = None,
) -> TicketRecord:
    return TicketRecord(
        id=f"t-{number}",
        number=number,
        thread_id="thread-1",
        kind=kind,
        priority=Priority.NORMAL,
        status="open",
        sla_due_at=due_at or _calendar().sla_due(created_at, 120),
        sla_state=state,
        first_response_at=first_response_at,
        created_at=created_at,
    )


def _service(repo: FakeTicketRepo, clock: FixedClock, audit: FakeAudit, bus: FakeEventBus):
    return SlaService(
        tickets=repo,
        audit=AuditService(audit, clock=clock),
        events=bus,
        clock=clock,
        calendar=_calendar(),
        first_response_minutes=120,
        emergency_minutes=15,
    )


def test_business_ticket_becomes_at_risk_once_then_breached_once() -> None:
    created = datetime(2026, 12, 1, 9, 0, tzinfo=CLINIC_TZ)
    due = datetime(2026, 12, 1, 11, 0, tzinfo=CLINIC_TZ)
    repo = FakeTicketRepo([_ticket(created_at=created, due_at=due)])
    audit, bus = FakeAudit(), FakeEventBus()
    clock = FixedClock(datetime(2026, 12, 1, 10, 30, tzinfo=CLINIC_TZ))
    service = _service(repo, clock, audit, bus)

    delta = service.refresh()
    assert [item.current for item in delta.transitions] == [SlaState.AT_RISK]
    assert delta.at_risk == ["CEI-2026-000001"]
    assert service.refresh().transitions == []
    assert bus.events == [("sla.at_risk", {"ticket": "CEI-2026-000001", "state": "at_risk"})]

    clock = FixedClock(datetime(2026, 12, 1, 11, 1, tzinfo=CLINIC_TZ))
    service = _service(repo, clock, audit, bus)
    delta = service.refresh()
    assert [item.current for item in delta.transitions] == [SlaState.BREACHED]
    assert delta.breached == ["CEI-2026-000001"]
    assert service.refresh().transitions == []
    assert [event for event, _ in bus.events] == ["sla.at_risk", "sla.breached"]
    assert [row.event for row in audit.rows] == ["sla.at_risk", "sla.breached"]


def test_emergency_uses_wall_clock_fifteen_minutes() -> None:
    created = datetime(2026, 12, 1, 9, 0, tzinfo=CLINIC_TZ)
    due = created + timedelta(minutes=15)
    repo = FakeTicketRepo(
        [
            _ticket(
                number="CEI-2026-000002",
                kind=TicketKind.EMERGENCY,
                created_at=created,
                due_at=due,
            )
        ]
    )
    audit, bus = FakeAudit(), FakeEventBus()
    service = _service(repo, FixedClock(created + timedelta(minutes=12)), audit, bus)

    delta = service.refresh()
    assert delta.at_risk == ["CEI-2026-000002"]
    service = _service(repo, FixedClock(due + timedelta(seconds=1)), audit, bus)
    delta = service.refresh()
    assert delta.breached == ["CEI-2026-000002"]


def test_acknowledged_ticket_keeps_first_response_and_stops_timer() -> None:
    created = datetime(2026, 12, 1, 9, 0, tzinfo=CLINIC_TZ)
    due = datetime(2026, 12, 1, 11, 0, tzinfo=CLINIC_TZ)
    repo = FakeTicketRepo(
        [
            _ticket(
                created_at=created,
                due_at=due,
                first_response_at=created + timedelta(minutes=10),
            )
        ]
    )
    clock = FixedClock(datetime(2026, 12, 1, 11, 30, tzinfo=CLINIC_TZ))
    audit, bus = FakeAudit(), FakeEventBus()
    service = _service(repo, clock, audit, bus)

    delta = service.refresh()
    assert delta.transitions == []
    assert repo.list_open()[0].sla_state is SlaState.ON_TIME
    summary = service.summary()
    assert summary.on_time == 1
    assert summary.breached == 0


def test_summary_counts_current_states() -> None:
    repo = FakeTicketRepo(
        [
            _ticket(number="CEI-2026-000001"),
            _ticket(number="CEI-2026-000002", state=SlaState.AT_RISK),
            _ticket(number="CEI-2026-000003", state=SlaState.BREACHED),
        ]
    )
    clock = FixedClock(NOW)
    service = _service(repo, clock, FakeAudit(), FakeEventBus())
    summary = service.summary()
    assert (summary.total, summary.on_time, summary.at_risk, summary.breached) == (3, 1, 1, 1)


def test_invalid_budget_is_rejected() -> None:
    repo = FakeTicketRepo([])
    clock = FixedClock(NOW)
    with pytest.raises(ValueError, match="positive"):
        SlaService(
            tickets=repo,
            audit=AuditService(FakeAudit(), clock=clock),
            events=FakeEventBus(),
            clock=clock,
            calendar=_calendar(),
            first_response_minutes=0,
            emergency_minutes=15,
        )
