"""Tool exposure matrix per identity status (S31, S42, T5).

The matrix is the single source of truth for which tools the LLM may see and
which the gate may execute. ``verify_identity`` is deliberately absent: only the
identity node calls it through the gate, never the model.
"""

from __future__ import annotations

from clinic_email_agent.domain.enums import IdentityStatus

__all__ = [
    "ALLOWED_TOOLS",
    "P2_TOOLS",
    "PUBLIC_TOOLS",
    "is_tool_allowed",
    "llm_visible_tools",
]

PUBLIC_TOOLS: frozenset[str] = frozenset(
    {
        "search_knowledge",
        "get_clinic_info",
        "list_services",
        "get_price",
        "find_available_slots",
    }
)

_ALWAYS_TOOLS: frozenset[str] = PUBLIC_TOOLS | {"request_human", "report_emergency"}

P2_TOOLS: frozenset[str] = frozenset(
    {
        "get_my_appointments",
        "book_appointment",
        "reschedule_appointment",
        "cancel_appointment",
    }
)

_UNVERIFIED_TOOLS: frozenset[str] = _ALWAYS_TOOLS | {"register_patient"}
_VERIFIED_TOOLS: frozenset[str] = _ALWAYS_TOOLS | P2_TOOLS

ALLOWED_TOOLS: dict[IdentityStatus, frozenset[str]] = {
    IdentityStatus.NOT_REQUESTED: _UNVERIFIED_TOOLS,
    IdentityStatus.UNVERIFIED: _UNVERIFIED_TOOLS,
    IdentityStatus.FAILED: _UNVERIFIED_TOOLS,
    IdentityStatus.LOCKED: _ALWAYS_TOOLS,
    IdentityStatus.VERIFIED: _VERIFIED_TOOLS,
}


def llm_visible_tools(status: IdentityStatus) -> frozenset[str]:
    """Return the tool names exposed to the LLM for ``status``."""
    return ALLOWED_TOOLS[status]


def is_tool_allowed(status: IdentityStatus, tool: str) -> bool:
    """Return whether the gate may execute ``tool`` for ``status``."""
    return tool in ALLOWED_TOOLS[status]
