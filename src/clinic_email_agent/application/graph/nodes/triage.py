"""Triage: security assessment and category routing (S17-S20, D22-D25)."""

from __future__ import annotations

from typing import Any

from clinic_email_agent.application.graph.deps import GraphDeps
from clinic_email_agent.application.graph.nodes._common import add_flags, parsed
from clinic_email_agent.application.graph.state import MailState
from clinic_email_agent.application.graph.traced import NodeFn
from clinic_email_agent.domain.enums import RiskFlag
from clinic_email_agent.domain.security.assess import assess


def make(deps: GraphDeps) -> NodeFn:
    """Build the triage node."""

    def node(state: MailState) -> dict[str, Any]:
        email = parsed(state)
        assessment = assess(email)
        released = bool((state.get("settings") or {}).get("released_from_quarantine"))
        sender = email.from_.addr.strip().lower()
        loop = sender.endswith("@ceibo-dental.example")
        flags = add_flags(state, *assessment.flags)
        if released:
            flags = add_flags({"risk_flags": flags}, RiskFlag.RELEASED_FROM_QUARANTINE)
        if loop and (
            sender != deps.settings.clinic_from.lower()
            or RiskFlag.SPOOFED_INTERNAL_SENDER in assessment.flags
            or RiskFlag.AUTH_FAIL in assessment.flags
        ):
            # A spoofed clinic sender is phishing, not an internal loop.
            loop = False
        deps.audit.append(
            f"agent:{state['run_id']}",
            "security.flagged",
            "message",
            state["message_id"],
            {
                "category": assessment.category.value,
                "phishing_score": round(assessment.phishing_score, 2),
                "spam_score": round(assessment.spam_score, 2),
                "flags": [flag.value for flag in assessment.flags],
                "injection": len(assessment.injection),
            },
            ts=deps.clock.now(),
        )
        return {
            "security": assessment.model_dump(mode="json"),
            "risk_flags": flags,
            "sender_is_clinic": loop,
        }

    return node


def route(state: MailState) -> str:  # noqa: PLR0911 - one return per routing branch
    """Route after triage: suppress, quarantine, human owned or continue."""
    if state.get("duplicate"):
        return "duplicate"
    if bool((state.get("settings") or {}).get("released_from_quarantine")):
        return "continue"
    if state.get("sender_is_clinic"):
        return "suppress"
    category = str(state.get("security", {}).get("category", "request"))
    if category in {"bounce", "auto_reply", "newsletter"}:
        return "suppress"
    if category in {"spam", "phishing"}:
        return "quarantine"
    if state.get("thread", {}).get("status") == "human":
        return "human_owned"
    return "continue"


__all__ = ["make", "route"]
