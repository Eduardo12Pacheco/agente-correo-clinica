"""Queue the draft for operator approval (R14, S35)."""

from __future__ import annotations

from typing import Any

from clinic_email_agent.application.graph.deps import GraphDeps
from clinic_email_agent.application.graph.nodes._common import flags
from clinic_email_agent.application.graph.state import MailState
from clinic_email_agent.application.graph.traced import NodeFn
from clinic_email_agent.application.ports.repositories import (
    CitationRecord,
    ProposedActionRecord,
)
from clinic_email_agent.domain.enums import ThreadStatus


def make(deps: GraphDeps) -> NodeFn:
    """Build the draft queueing node."""

    def node(state: MailState) -> dict[str, Any]:
        draft = state["draft"]
        ticket = state.get("ticket", {})
        thread = state.get("thread", {})
        citations = [CitationRecord.model_validate(item) for item in draft.get("citations", [])]
        actions = [
            ProposedActionRecord.model_validate(item) for item in state.get("proposed_actions", [])
        ]
        confidence = float(state.get("facts", {}).get("retrieval_confidence", 0.0))
        pending = deps.draft_service.create_pending(
            thread_id=str(thread.get("thread_id")),
            ticket_id=str(ticket.get("id")) if ticket.get("id") else None,
            message_id=state["message_id"],
            subject=str(draft.get("subject", "")),
            body_text=str(draft.get("body_text", "")),
            citations=citations,
            proposed_actions=actions,
            policy=dict(state.get("policy", {})),
            flags=flags(state),
            confidence=confidence,
            graph_thread_id=f"msg-{state['run_id']}",
        )
        outcome = str(state.get("policy", {}).get("outcome", "queue"))
        identity_status = str(state.get("identity", {}).get("status", "not_requested"))
        if thread.get("status") != "locked" and identity_status != "locked":
            deps.threads.set_status(
                str(thread.get("thread_id")),
                ThreadStatus.HUMAN if outcome == "handoff" else ThreadStatus.PENDING_APPROVAL,
            )
        deps.messages.mark_status(state["message_id"], "processing", draft_id=pending.id)
        return {
            "draft_id": pending.id,
            "draft": {**draft, "id": pending.id},
            "outcome": {"status": outcome},
        }

    return node


__all__ = ["make"]
