"""Tool registry: one definition per tool and the LLM-visible subset (S42).

The registry is the single source of truth for the tool name, argument/result
models, mutability and risk. ``llm_specs`` filters it through the identity tool
matrix, so the model can never even see a tool it may not call.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from clinic_email_agent.application.ports.llm import ToolSpec
from clinic_email_agent.application.tools.schemas import (
    TOOL_ARG_MODELS,
    TOOL_DESCRIPTIONS,
    TOOL_RESULT_MODELS,
    TOOL_SPECS,
)
from clinic_email_agent.domain.enums import IdentityStatus, RiskLevel
from clinic_email_agent.domain.policy.tool_matrix import llm_visible_tools


@dataclass(frozen=True)
class ToolDefinition:
    """Static metadata of one tool."""

    name: str
    description: str
    args_model: type[BaseModel]
    result_model: type[BaseModel]
    mutating: bool
    llm_visible: bool
    risk: RiskLevel


_MUTATING = frozenset(
    {"register_patient", "book_appointment", "reschedule_appointment", "cancel_appointment"}
)
_MEDIUM = frozenset(
    {
        "register_patient",
        "get_my_appointments",
        "book_appointment",
        "reschedule_appointment",
        "cancel_appointment",
    }
)
_HIDDEN = frozenset({"verify_identity"})


def _definition(name: str) -> ToolDefinition:
    risk = RiskLevel.MEDIUM if name in _MEDIUM else RiskLevel.LOW
    return ToolDefinition(
        name=name,
        description=TOOL_DESCRIPTIONS[name],
        args_model=TOOL_ARG_MODELS[name],
        result_model=TOOL_RESULT_MODELS[name],
        mutating=name in _MUTATING,
        llm_visible=name not in _HIDDEN,
        risk=risk,
    )


TOOL_DEFINITIONS: dict[str, ToolDefinition] = {name: _definition(name) for name in TOOL_ARG_MODELS}


def get_tool(name: str) -> ToolDefinition | None:
    """Return the definition of ``name`` or ``None`` for unknown/forbidden tools."""
    return TOOL_DEFINITIONS.get(name)


def llm_specs(identity_status: IdentityStatus) -> list[ToolSpec]:
    """Return the tool schemas the LLM may see for ``identity_status``."""
    allowed = llm_visible_tools(identity_status)
    names = sorted(
        name
        for name, definition in TOOL_DEFINITIONS.items()
        if definition.llm_visible and name in allowed
    )
    return [TOOL_SPECS[name] for name in names]


def definitions_for(identity_status: IdentityStatus) -> list[ToolDefinition]:
    """Return the visible definitions for ``identity_status`` (UI policy view)."""
    allowed = llm_visible_tools(identity_status)
    return [
        definition
        for name, definition in sorted(TOOL_DEFINITIONS.items())
        if definition.llm_visible and name in allowed
    ]


def as_public_table() -> list[dict[str, Any]]:
    """Return a JSON-safe policy table for the read-only API/UI."""
    return [
        {
            "name": definition.name,
            "description": definition.description,
            "mutating": definition.mutating,
            "llm_visible": definition.llm_visible,
            "risk": definition.risk.value,
        }
        for definition in TOOL_DEFINITIONS.values()
    ]


__all__ = [
    "TOOL_DEFINITIONS",
    "ToolDefinition",
    "as_public_table",
    "definitions_for",
    "get_tool",
    "llm_specs",
]
