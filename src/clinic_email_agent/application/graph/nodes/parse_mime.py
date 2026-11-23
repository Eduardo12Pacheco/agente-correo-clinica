"""Parse MIME through the parser port (S9-S14)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from clinic_email_agent.application.graph.deps import GraphDeps
from clinic_email_agent.application.graph.state import MailState
from clinic_email_agent.application.graph.traced import NodeFn
from clinic_email_agent.domain.clock import ensure_aware
from clinic_email_agent.domain.models import ParsedEmail


def make(deps: GraphDeps) -> NodeFn:
    """Build the MIME parsing node."""

    def node(state: MailState) -> dict[str, Any]:
        raw = deps.raw_store.get(state["raw_sha256"])
        received_at = ensure_aware(datetime.fromisoformat(state["received_at"]))
        email: ParsedEmail = deps.parser.parse(raw, received_at=received_at)
        deps.audit.append(
            f"agent:{state['run_id']}",
            "mail.parsed",
            "message",
            state["message_id"],
            {
                "warnings": len(email.parse_warnings),
                "attachments": len(email.attachments),
                "hidden_segments": len(email.hidden_segments),
                "size": email.size,
            },
            ts=received_at,
        )
        deps.events.publish(
            "mail.parsed",
            {
                "message_id": state["message_id"],
                "subject": email.subject[:200],
                "attachments": len(email.attachments),
                "hidden_segments": len(email.hidden_segments),
                "body_chars": len(email.body_new),
            },
        )
        return {"parsed": email.model_dump(mode="json")}

    return node


__all__ = ["make"]
