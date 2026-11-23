"""Small helpers shared by the pipeline nodes."""

from __future__ import annotations

from typing import Any

from clinic_email_agent.application.graph.state import MailState
from clinic_email_agent.domain.enums import RiskFlag
from clinic_email_agent.domain.models import ParsedEmail, PolicyDecision

_MAX_EVIDENCE = 80


def parsed(state: MailState) -> ParsedEmail:
    """Rebuild the parsed email from JSON state."""
    return ParsedEmail.model_validate(state["parsed"])


def flags(state: MailState) -> list[RiskFlag]:
    """Return the risk flags currently recorded in state."""
    return [RiskFlag(value) for value in state.get("risk_flags", [])]


def add_flags(state: MailState, *values: RiskFlag) -> list[str]:
    """Merge ``values`` into the state flags preserving order."""
    merged = list(state.get("risk_flags", []))
    for flag in values:
        if flag.value not in merged:
            merged.append(flag.value)
    return merged


def remove_flags(state: MailState, *values: RiskFlag) -> list[str]:
    """Drop ``values`` from the state flags."""
    dropped = {flag.value for flag in values}
    return [value for value in state.get("risk_flags", []) if value not in dropped]


def evidence(text: str) -> str:
    """Truncate evidence strings and escape control characters (D25)."""
    compact = " ".join(text.split())
    escaped = "".join(
        character if character.isprintable() else f"\\x{ord(character):02x}"
        for character in compact
    )
    return escaped[:_MAX_EVIDENCE]


def policy_dict(decision: PolicyDecision) -> dict[str, Any]:
    """JSON view of a policy decision stored in state."""
    return decision.model_dump(mode="json")


def intent_value(state: MailState) -> str:
    """Return the intent label of the state (defaults to ``otro``)."""
    return str(state.get("intent", {}).get("label", "otro"))


__all__ = [
    "add_flags",
    "evidence",
    "flags",
    "intent_value",
    "parsed",
    "policy_dict",
    "remove_flags",
]
