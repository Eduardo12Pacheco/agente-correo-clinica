"""Threading and ticket assignment (D20, D21, S15, S16)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from clinic_email_agent.application.graph.deps import GraphDeps
from clinic_email_agent.application.graph.nodes._common import add_flags, parsed
from clinic_email_agent.application.graph.state import MailState
from clinic_email_agent.application.graph.traced import NodeFn
from clinic_email_agent.application.ports.repositories import (
    ThreadRecord,
    TicketRecord,
)
from clinic_email_agent.domain.clock import ensure_aware
from clinic_email_agent.domain.enums import Priority, SlaState, ThreadStatus, TicketKind
from clinic_email_agent.domain.threading import (
    ThreadIndex,
    ThreadRef,
    decide_thread,
    normalise_subject,
)
from clinic_email_agent.domain.tickets import format_ticket


class _RepositoryThreadIndex(ThreadIndex):
    """Thread lookups backed by the repository ports."""

    def __init__(self, deps: GraphDeps) -> None:
        self._deps = deps

    def _ref(self, thread_id: str) -> ThreadRef | None:
        thread = self._deps.threads.get(thread_id)
        if thread is None:
            return None
        return ThreadRef(
            thread_id=thread.id,
            participants=frozenset(thread.participants),
            last_message_at=thread.last_message_at,
        )

    def by_message_id(self, message_id: str) -> ThreadRef | None:
        message = self._deps.messages.by_message_id_header(message_id)
        if message is None or message.thread_id is None:
            return None
        return self._ref(message.thread_id)

    def by_ticket(self, ticket: str) -> ThreadRef | None:
        ticket_record = self._deps.tickets.by_number(ticket)
        if ticket_record is None or ticket_record.thread_id is None:
            return None
        return self._ref(ticket_record.thread_id)

    def recent_by_subject(
        self, norm_subject: str, sender: str, since: datetime
    ) -> ThreadRef | None:
        for thread in self._deps.threads.list(limit=500):
            if thread.subject_norm != norm_subject:
                continue
            if ensure_aware(thread.last_message_at) < since:
                continue
            participants = {item.lower() for item in thread.participants}
            if sender.lower() in participants:
                return self._ref(thread.id)
        return None


def _new_thread(deps: GraphDeps, state: MailState) -> ThreadRecord:
    email = parsed(state)
    now = ensure_aware(datetime.fromisoformat(state["received_at"]))
    thread = ThreadRecord(
        id=str(uuid.uuid4()),
        subject_norm=normalise_subject(email.subject),
        status=ThreadStatus.BOT,
        participants=[email.from_.addr.lower()],
        last_message_at=now,
        created_at=now,
    )
    deps.threads.create(thread)
    return thread


def make(deps: GraphDeps) -> NodeFn:
    """Build the thread/ticket node."""

    index = _RepositoryThreadIndex(deps)

    def node(state: MailState) -> dict[str, Any]:
        email = parsed(state)
        now = ensure_aware(datetime.fromisoformat(state["received_at"]))
        decision = decide_thread(email, index, now=now)
        flags = add_flags(state, *decision.flags)
        thread: ThreadRecord | None
        if decision.thread_id is None:
            thread = _new_thread(deps, state)
        else:
            thread = deps.threads.get(decision.thread_id)
            if thread is None:  # pragma: no cover - index and repo disagree
                thread = _new_thread(deps, state)
            else:
                deps.threads.touch(
                    thread.id, last_message_at=now, participant=email.from_.addr.lower()
                )
                thread = deps.threads.get(thread.id)
                if thread is None:  # pragma: no cover - defensive
                    raise KeyError(decision.thread_id)
                if thread.status is ThreadStatus.CLOSED:
                    deps.threads.set_status(thread.id, ThreadStatus.BOT)
                    thread = deps.threads.get(thread.id)
        if thread is None:  # pragma: no cover - defensive
            raise RuntimeError("thread could not be resolved")
        ticket = deps.tickets.open_for_thread(thread.id)
        created = False
        if ticket is None:
            year = now.year
            number = format_ticket(year, deps.tickets.allocate_number(year))
            due = deps.calendar.add_business_minutes(
                now, int(state.get("settings", {}).get("sla_first_response_minutes", 120))
            )
            ticket = TicketRecord(
                id=str(uuid.uuid4()),
                number=number,
                thread_id=thread.id,
                kind=TicketKind.GENERAL,
                priority=Priority.NORMAL,
                status="open",
                sla_due_at=due,
                sla_state=SlaState.ON_TIME,
                created_at=now,
            )
            deps.tickets.create(ticket)
            created = True
        deps.messages.link(state["message_id"], thread_id=thread.id, ticket_id=ticket.id)
        deps.audit.append(
            f"agent:{state['run_id']}",
            "mail.threaded",
            "thread",
            thread.id,
            {
                "reason": decision.reason,
                "ticket": ticket.number,
                "ticket_created": created,
            },
            ts=now,
        )
        return {
            "thread": {
                "thread_id": thread.id,
                "status": thread.status.value,
                "locked_until": thread.locked_until.isoformat() if thread.locked_until else None,
                "is_new": decision.thread_id is None,
            },
            "ticket": {
                "id": ticket.id,
                "number": ticket.number,
                "kind": ticket.kind.value,
                "priority": ticket.priority.value,
                "sla_due_at": ticket.sla_due_at.isoformat() if ticket.sla_due_at else None,
                "is_new": created,
            },
            "risk_flags": flags,
        }

    return node


__all__ = ["make"]
