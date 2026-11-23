"""The only interrupt of the pipeline: operator draft approval (S40, D33)."""

from __future__ import annotations

from typing import Any

from langgraph.types import interrupt

from clinic_email_agent.application.graph.state import MailState
from clinic_email_agent.application.graph.traced import NodeFn


def make() -> NodeFn:
    """Build the approval interrupt node (no side effects before ``interrupt``)."""

    def node(state: MailState) -> dict[str, Any]:
        payload = interrupt(
            {
                "draft_id": state.get("draft_id"),
                "ticket": state.get("ticket", {}).get("number"),
                "kind": "draft_approval",
            }
        )
        return {"approval": payload if isinstance(payload, dict) else {"action": "reject"}}

    return node


__all__ = ["make"]
