"""Auto-send terminal: guarded send, SLA and audit (R13, S34)."""

from __future__ import annotations

from typing import Any

from clinic_email_agent.application.graph.deps import GraphDeps
from clinic_email_agent.application.graph.nodes._common import parsed
from clinic_email_agent.application.graph.state import MailState
from clinic_email_agent.application.graph.traced import NodeFn
from clinic_email_agent.application.ports.mail import OutgoingMessage
from clinic_email_agent.domain.errors import PolicyViolation


def make(deps: GraphDeps) -> NodeFn:
    """Build the auto-send node."""

    def node(state: MailState) -> dict[str, Any]:
        email = parsed(state)
        draft = state["draft"]
        ticket = state.get("ticket", {})
        references = [*email.references, email.message_id] if email.message_id else []
        message = OutgoingMessage(
            from_addr=deps.settings.clinic_from,
            from_name=deps.settings.clinic_from_name,
            to=[email.from_.addr],
            subject=str(draft.get("subject", "")),
            body_text=str(draft.get("body_text", "")),
            in_reply_to=email.message_id,
            references=[item for item in references if item],
            kind="auto",
            ticket=str(ticket.get("number", "")),
        )
        try:
            receipt = deps.sender.send(message)
        except PolicyViolation as exc:
            deps.messages.mark_status(state["message_id"], "failed", error="output_blocked")
            deps.audit.append(
                f"agent:{state['run_id']}",
                "policy.blocked_output",
                "message",
                state["message_id"],
                {"codes": exc.violations},
                ts=deps.clock.now(),
            )
            return {"outcome": {"status": "failed"}}
        deps.messages.mark_status(state["message_id"], "processed")
        deps.messages.move(state["message_id"], "Procesados")
        if ticket.get("id"):
            deps.tickets.mark_first_response(ticket["id"], deps.clock.now())
        deps.audit.append(
            f"agent:{state['run_id']}",
            "mail.auto_sent",
            "message",
            state["message_id"],
            {"ticket": ticket.get("number", ""), "sent_message_id": receipt.message_id},
            ts=deps.clock.now(),
        )
        deps.events.publish(
            "mail.auto_sent",
            {"message_id": state["message_id"], "ticket": ticket.get("number", "")},
        )
        return {"outcome": {"status": "auto_send", "sent_message_id": receipt.message_id}}

    return node


__all__ = ["make"]
