"""RFC 3834 acknowledgement after queueing (S36, D31)."""

from __future__ import annotations

from typing import Any

from clinic_email_agent.application.graph.deps import GraphDeps
from clinic_email_agent.application.graph.nodes._common import parsed
from clinic_email_agent.application.graph.state import MailState
from clinic_email_agent.application.graph.traced import NodeFn
from clinic_email_agent.application.services.ack import AckContext
from clinic_email_agent.domain.enums import Intent, MailCategory


def make(deps: GraphDeps) -> NodeFn:
    """Build the acknowledgement node."""

    def node(state: MailState) -> dict[str, Any]:
        email = parsed(state)
        ticket = state.get("ticket", {})
        security = state.get("security", {})
        emergency = str(state.get("intent", {}).get("label")) == Intent.EMERGENCIA.value
        kind = "emergency_ack" if emergency else "ack"
        auth = security.get("auth", {})
        outcome = deps.ack.maybe_send(
            AckContext(
                parsed=email,
                ticket_number=str(ticket.get("number", "")),
                ticket_id=str(ticket.get("id", "")),
                category=MailCategory(str(security.get("category", "request"))),
                kind=kind,
                auth_failed=any(value == "fail" for value in auth.values()),
            )
        )
        return {
            "ack": {
                "sent": outcome.sent,
                "message_id": outcome.message_id,
                "skipped_reason": outcome.skipped_reason,
            }
        }

    return node


__all__ = ["make"]
