"""Terminal nodes: suppress, quarantine, human-owned and finalize (R01-R04)."""

from __future__ import annotations

from typing import Any

from clinic_email_agent.application.graph.deps import GraphDeps
from clinic_email_agent.application.graph.state import MailState
from clinic_email_agent.application.graph.traced import NodeFn
from clinic_email_agent.domain.enums import Outcome


def _move(
    deps: GraphDeps,
    state: MailState,
    *,
    folder: str,
    status: str,
    outcome: Outcome,
) -> dict[str, Any]:
    deps.messages.move(state["message_id"], folder)
    deps.messages.mark_status(state["message_id"], status)
    return {"outcome": {"status": outcome.value}}


def make_suppress(deps: GraphDeps) -> NodeFn:
    """Build the suppress terminal (automatic mail, loops)."""

    def node(state: MailState) -> dict[str, Any]:
        result = _move(
            deps, state, folder="Automaticos", status="suppressed", outcome=Outcome.SUPPRESS
        )
        deps.audit.append(
            f"agent:{state['run_id']}",
            "mail.suppressed",
            "message",
            state["message_id"],
            {"category": state.get("security", {}).get("category", "")},
            ts=deps.clock.now(),
        )
        deps.events.publish("mail.suppressed", {"message_id": state["message_id"]})
        return result

    return node


def make_quarantine(deps: GraphDeps) -> NodeFn:
    """Build the quarantine terminal (spam and phishing)."""

    def node(state: MailState) -> dict[str, Any]:
        result = _move(
            deps, state, folder="Cuarentena", status="quarantined", outcome=Outcome.QUARANTINE
        )
        deps.audit.append(
            f"agent:{state['run_id']}",
            "mail.quarantined",
            "message",
            state["message_id"],
            {"category": state.get("security", {}).get("category", "")},
            ts=deps.clock.now(),
        )
        deps.events.publish("mail.quarantined", {"message_id": state["message_id"]})
        return result

    return node


def make_human_owned(deps: GraphDeps) -> NodeFn:
    """Build the human-owned terminal: attach the message, never reply (R04)."""

    def node(state: MailState) -> dict[str, Any]:
        deps.messages.mark_status(state["message_id"], "processed")
        deps.events.publish(
            "thread.updated",
            {"thread_id": state["thread"]["thread_id"], "status": "human"},
        )
        return {"outcome": {"status": Outcome.HUMAN_OWNED.value}}

    return node


def make_finalize(deps: GraphDeps) -> NodeFn:
    """Build the final node: trace, idempotency marker and SSE completion."""

    def node(state: MailState) -> dict[str, Any]:
        outcome = state.get("outcome", {}) or {"status": "processed"}
        status = str(outcome.get("status", "processed"))
        message_id = state.get("message_id")
        if message_id and status not in {"duplicate"}:
            current = deps.messages.by_id(message_id)
            if current is not None and current.status in {"received", "processing"}:
                deps.messages.mark_status(message_id, "processed")
            if state.get("account_id"):
                with_marker = f"raw:{state['raw_sha256']}"
                if not deps.messages.is_processed(state["account_id"], with_marker):
                    deps.messages.mark_processed(state["account_id"], with_marker)
        ticket_id = current.ticket_id if current is not None else None
        deps.tracer.finish_run(
            state["run_id"],
            status="ok" if status != "failed" else "failed",
            outcome=status,
            message_id=message_id or None,
            ticket_id=ticket_id,
        )
        deps.events.publish(
            "pipeline.finished",
            {"run_id": state["run_id"], "outcome": status, "message_id": message_id},
        )
        return {"outcome": {**outcome, "status": status}}

    return node


__all__ = ["make_finalize", "make_human_owned", "make_quarantine", "make_suppress"]
