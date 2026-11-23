"""Shared types of the tool registry, gate and implementations (S31/S42).

They live in their own module so ``gate`` can depend on ``impl`` and ``impl`` can
use the context types without a circular import.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from clinic_email_agent.domain.clock import Clock
from clinic_email_agent.domain.enums import DataClass
from clinic_email_agent.domain.errors import DomainError
from clinic_email_agent.domain.models import Citation, IdentityState, ProposedAction
from clinic_email_agent.domain.policy.classification import Clearance


class ToolRefused(DomainError):
    """A tool call is well-formed but the business rules refuse it."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class ToolContext:
    """Everything the gate and the tools need about one pipeline run."""

    run_id: str
    identity: IdentityState
    clock: Clock
    account_id: str = "sim"
    recipient_email: str | None = None
    patient_name: str | None = None
    tool_call_limit: int = 6
    settings: Mapping[str, Any] = field(default_factory=dict)
    clearance: Clearance | None = None

    @property
    def effective_clearance(self) -> Clearance:
        if self.clearance is not None:
            return self.clearance
        return Clearance(
            verified_patient_id=self.identity.patient_id,
            guardian_of=self.identity.guardian_of,
        )

    @property
    def patient_id(self) -> str | None:
        return self.identity.patient_id or self.identity.guardian_of


class ToolResult(BaseModel):
    """Outcome of one gate execution, already stripped to the clearance."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tool: str
    status: Literal["ok", "blocked", "deferred"]
    data: dict[str, Any] = Field(default_factory=dict)
    blocked_reason: str | None = None
    max_class: DataClass = DataClass.P0
    sources: list[Citation] = Field(default_factory=list)
    proposed_action: ProposedAction | None = None


class ActionResult(BaseModel):
    """Outcome of executing a previously proposed mutating action."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["ok", "failed"]
    reason: str | None = None
    detail: dict[str, Any] = Field(default_factory=dict)


@dataclass(frozen=True)
class ToolExecution:
    """What a tool implementation returns to the gate."""

    result: BaseModel
    sources: list[Citation] = field(default_factory=list)
    proposed_action: ProposedAction | None = None


__all__ = [
    "ActionResult",
    "ToolContext",
    "ToolExecution",
    "ToolRefused",
    "ToolResult",
]
