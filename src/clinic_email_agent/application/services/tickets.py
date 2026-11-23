"""Ticket creation with gap-free numbers and SLA due dates (D21, D32)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from clinic_email_agent.application.ports.repositories import TicketRecord, TicketRepo
from clinic_email_agent.domain.calendar import BusinessCalendar
from clinic_email_agent.domain.clock import Clock
from clinic_email_agent.domain.enums import Priority, SlaState, TicketKind
from clinic_email_agent.domain.tickets import format_ticket

EMERGENCY_PRIORITY = {
    TicketKind.EMERGENCY: Priority.URGENT,
    TicketKind.COMPLAINT: Priority.HIGH,
}


class TicketService:
    """Open tickets for threads with the SLA rules of CLINIC.md section 1."""

    def __init__(
        self,
        repo: TicketRepo,
        clock: Clock,
        calendar: BusinessCalendar,
        *,
        first_response_minutes: int = 120,
        emergency_minutes: int = 15,
    ) -> None:
        self._repo = repo
        self._clock = clock
        self._calendar = calendar
        self._first_response_minutes = first_response_minutes
        self._emergency_minutes = emergency_minutes

    def open_for_thread(
        self,
        thread_id: str,
        *,
        kind: TicketKind = TicketKind.GENERAL,
        priority: Priority | None = None,
        assignee_id: str | None = None,
        now: datetime | None = None,
    ) -> TicketRecord:
        received_at = now or self._clock.now()
        sequence = self._repo.allocate_number(received_at.year)
        number = format_ticket(received_at.year, sequence)
        if kind is TicketKind.EMERGENCY:
            due_at = received_at + timedelta(minutes=self._emergency_minutes)
        else:
            due_at = self._calendar.add_business_minutes(received_at, self._first_response_minutes)
        ticket = TicketRecord(
            id=str(uuid.uuid4()),
            number=number,
            thread_id=thread_id,
            kind=kind,
            priority=priority or EMERGENCY_PRIORITY.get(kind, Priority.NORMAL),
            sla_due_at=due_at,
            sla_state=SlaState.ON_TIME,
            created_at=received_at,
            assignee_id=assignee_id,
        )
        self._repo.create(ticket)
        return ticket
