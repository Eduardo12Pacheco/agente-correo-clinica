"""SLA refresh service: business and emergency timers (S37, D32).

The service only *observes* persisted tickets; ``DraftService`` and the
``send_auto`` node set ``first_response_at``. Each ticket transitions at most
once per state, so repeated refreshes never duplicate audit or SSE events.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from clinic_email_agent.application.ports.audit import AuditPort
from clinic_email_agent.application.ports.events import EventBusPort
from clinic_email_agent.application.ports.repositories import TicketRecord, TicketRepo
from clinic_email_agent.application.services.audit import AuditService
from clinic_email_agent.application.services.events import null_event_bus
from clinic_email_agent.domain.calendar import (
    BusinessCalendar,
    sla_state,
    sla_state_wallclock,
)
from clinic_email_agent.domain.clock import Clock, SystemClock, ensure_aware
from clinic_email_agent.domain.enums import SlaState, TicketKind

_RANK = {SlaState.ON_TIME: 0, SlaState.AT_RISK: 1, SlaState.BREACHED: 2}


class SlaTransition(BaseModel):
    """One persisted SLA state change."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ticket_id: str
    ticket_number: str
    previous: SlaState
    current: SlaState


class SlaDelta(BaseModel):
    """Tickets whose SLA state changed during one refresh."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    transitions: list[SlaTransition] = Field(default_factory=list)
    total: int = 0

    @property
    def at_risk(self) -> list[str]:
        """Ticket numbers that just became ``at_risk``."""
        return [item.ticket_number for item in self.transitions if item.current is SlaState.AT_RISK]

    @property
    def breached(self) -> list[str]:
        """Ticket numbers that just became ``breached``."""
        return [
            item.ticket_number for item in self.transitions if item.current is SlaState.BREACHED
        ]


class SlaSummary(BaseModel):
    """Current SLA counters over open tickets."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    total: int = 0
    on_time: int = 0
    at_risk: int = 0
    breached: int = 0


class SlaService:
    """Recompute SLA states and publish each transition exactly once."""

    def __init__(  # noqa: PLR0913 - explicit timers keep the service testable
        self,
        *,
        tickets: TicketRepo,
        audit: AuditPort | AuditService,
        events: EventBusPort | None = None,
        clock: Clock | None = None,
        calendar: BusinessCalendar,
        first_response_minutes: int = 120,
        emergency_minutes: int = 15,
    ) -> None:
        if first_response_minutes <= 0 or emergency_minutes <= 0:
            raise ValueError("SLA budgets must be positive")
        self._tickets = tickets
        self._audit = (
            audit
            if isinstance(audit, AuditService)
            else AuditService(audit, clock or SystemClock())
        )
        self._events = events or null_event_bus()
        self._clock = clock or SystemClock()
        self._calendar = calendar
        self._first_response_minutes = first_response_minutes
        self._emergency_minutes = emergency_minutes

    def refresh(self, now: datetime | None = None) -> SlaDelta:
        """Advance every open ticket whose state crossed a threshold."""
        current = ensure_aware(now) if now is not None else self._clock.now()
        transitions: list[SlaTransition] = []
        open_tickets = self._tickets.list_open()
        for ticket in open_tickets:
            due = ticket.sla_due_at
            if due is None:
                continue
            target = self._target_state(ticket, current)
            if not self._should_update(ticket.sla_state, target, ticket.first_response_at):
                continue
            self._tickets.set_sla(ticket.id, ensure_aware(due), target)
            transition = SlaTransition(
                ticket_id=ticket.id,
                ticket_number=ticket.number,
                previous=ticket.sla_state,
                current=target,
            )
            transitions.append(transition)
            self._record(ticket.number, target)
        return SlaDelta(transitions=transitions, total=len(open_tickets))

    def summary(self) -> SlaSummary:
        """Count the persisted states of every open ticket."""
        tickets = self._tickets.list_open()
        counts = {
            SlaState.ON_TIME: 0,
            SlaState.AT_RISK: 0,
            SlaState.BREACHED: 0,
        }
        for ticket in tickets:
            counts[ticket.sla_state] += 1
        return SlaSummary(
            total=len(tickets),
            on_time=counts[SlaState.ON_TIME],
            at_risk=counts[SlaState.AT_RISK],
            breached=counts[SlaState.BREACHED],
        )

    # ------------------------------------------------------------------ internals
    def _target_state(self, ticket: TicketRecord, now: datetime) -> SlaState:
        if ticket.first_response_at is not None:
            return SlaState.ON_TIME
        due = ensure_aware(ticket.sla_due_at)  # type: ignore[arg-type]
        if ticket.kind is TicketKind.EMERGENCY:
            return sla_state_wallclock(now, due, self._emergency_minutes)
        return sla_state(
            now,
            ensure_aware(ticket.created_at),
            due,
            self._calendar,
            self._first_response_minutes,
        )

    @staticmethod
    def _should_update(previous: SlaState, target: SlaState, first_response: object) -> bool:
        if previous is target:
            return False
        if target is SlaState.ON_TIME:
            # Only a recorded first response resolves a timer; time never
            # moves a ticket back to on_time on its own.
            return first_response is not None
        return _RANK[target] > _RANK[previous]

    def _record(self, ticket_number: str, state: SlaState) -> None:
        if state is SlaState.ON_TIME:
            return
        event = f"sla.{state.value}"
        self._audit.append(
            "sla_service",
            event,
            "ticket",
            ticket_number,
            {"ticket": ticket_number, "state": state.value},
        )
        self._events.publish(event, {"ticket": ticket_number, "state": state.value})


__all__ = ["SlaDelta", "SlaService", "SlaSummary", "SlaTransition"]
