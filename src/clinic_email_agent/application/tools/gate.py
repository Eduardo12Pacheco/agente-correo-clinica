"""The policy gate: the only way an agent tool can execute (S42, S31).

The gate enforces, in order: call limit, known tool, LLM visibility, identity
tool matrix, argument validation, business rules, clearance stripping and audit.
The LLM only ever receives the stripped JSON view; a blocked call returns a
typed reason instead of raising, so an adversarial model cannot crash the run.
"""

from __future__ import annotations

import json

from pydantic import ValidationError

from clinic_email_agent.application.ports.audit import AuditPort
from clinic_email_agent.application.ports.events import EventBusPort
from clinic_email_agent.application.ports.llm import ToolCall
from clinic_email_agent.application.services.events import null_event_bus
from clinic_email_agent.application.tools.impl import ToolServices
from clinic_email_agent.application.tools.models import (
    ActionResult,
    ToolContext,
    ToolRefused,
    ToolResult,
)
from clinic_email_agent.application.tools.registry import ToolDefinition, get_tool
from clinic_email_agent.domain.clock import Clock
from clinic_email_agent.domain.enums import DataClass
from clinic_email_agent.domain.models import ProposedAction
from clinic_email_agent.domain.policy.classification import max_class, strip_above
from clinic_email_agent.domain.policy.redaction import redact_text
from clinic_email_agent.domain.policy.tool_matrix import is_tool_allowed


def _redacted_args(args: dict[str, object]) -> str:
    """Describe argument shape without persisting user-provided values (D34)."""
    summary = {
        key: {"type": type(value).__name__, "length": len(str(value))}
        for key, value in sorted(args.items())
    }
    return redact_text(json.dumps(summary, ensure_ascii=False, sort_keys=True))


class ToolGate:
    """Validate, execute, strip and audit one tool call at a time."""

    def __init__(
        self,
        services: ToolServices,
        *,
        audit: AuditPort | None = None,
        events: EventBusPort | None = None,
        clock: Clock | None = None,
    ) -> None:
        self._services = services
        self._audit = audit
        self._events = events or null_event_bus()
        self._clock = clock
        self._counts: dict[str, int] = {}

    @property
    def services(self) -> ToolServices:
        return self._services

    @property
    def calls(self) -> dict[str, int]:
        """Per-run executed/attempted call counts (tests and traces)."""
        return dict(self._counts)

    def execute(  # noqa: PLR0911 - one explicit branch per policy check
        self,
        call: ToolCall,
        ctx: ToolContext,
        *,
        internal: bool = False,
    ) -> ToolResult:
        """Execute one tool call after the policy checks."""
        count = self._counts.get(ctx.run_id, 0) + 1
        self._counts[ctx.run_id] = count
        limit = int(ctx.settings.get("tool_call_limit", ctx.tool_call_limit))
        if count > limit:
            return self._blocked(call, ctx, "call_limit")
        definition = get_tool(call.name)
        if definition is None:
            return self._blocked(call, ctx, "unknown_tool")
        if not definition.llm_visible and not internal:
            return self._blocked(call, ctx, "not_permitted")
        if internal and call.name != "verify_identity":
            return self._blocked(call, ctx, "not_permitted")
        if not internal and not is_tool_allowed(ctx.identity.status, call.name):
            return self._blocked(call, ctx, "not_permitted")
        try:
            args = definition.args_model.model_validate(call.args)
        except ValidationError:
            return self._blocked(call, ctx, "invalid_args")
        try:
            execution = self._services.invoke(call.name, args, ctx, call_number=count)
        except ToolRefused as refusal:
            return self._blocked(call, ctx, refusal.reason)
        except ValidationError:
            return self._blocked(call, ctx, "invalid_args")
        value = execution.result
        clearance = ctx.effective_clearance
        data = strip_above(value, clearance, ctx.patient_id)
        result = ToolResult(
            tool=call.name,
            status="deferred" if execution.proposed_action is not None else "ok",
            data=data,
            max_class=max_class(value),
            sources=execution.sources,
            proposed_action=execution.proposed_action,
        )
        self._audit_event(
            ctx,
            "tool.called",
            {
                "tool": call.name,
                "risk": definition.risk.value,
                "max_class": result.max_class.code,
                "status": result.status,
                "args": _redacted_args(call.args),
            },
            call.name,
        )
        self._events.publish(
            "tool.called",
            {"tool": call.name, "status": result.status, "max_class": result.max_class.code},
        )
        return result

    def execute_proposed_action(
        self,
        action: ProposedAction,
        ctx: ToolContext,
        *,
        processed: tuple[str, ...] = (),
    ) -> ActionResult:
        """Execute an approved mutating action exactly once."""
        result: ActionResult = self._services.execute_action(action, ctx, processed=processed)
        event = "action.executed" if result.status == "ok" else "action.failed"
        self._audit_event(
            ctx,
            event,
            {
                "kind": action.kind.value,
                "idempotency_key": action.idempotency_key,
                "reason": result.reason or "",
            },
            action.kind.value,
        )
        return result

    # ------------------------------------------------------------------ helpers
    def _blocked(self, call: ToolCall, ctx: ToolContext, reason: str) -> ToolResult:
        self._audit_event(
            ctx,
            "tool.blocked",
            {
                "tool": call.name,
                "reason": reason,
                "args": _redacted_args(call.args),
            },
            call.name,
        )
        self._events.publish("tool.blocked", {"tool": call.name, "reason": reason})
        return ToolResult(
            tool=call.name,
            status="blocked",
            blocked_reason=reason,
            max_class=DataClass.P0,
        )

    def _audit_event(
        self,
        ctx: ToolContext,
        event: str,
        payload: dict[str, object],
        subject_id: str,
    ) -> None:
        if self._audit is None:
            return
        now = (self._clock or ctx.clock).now()
        self._audit.append(
            f"agent:{ctx.run_id}",
            event,
            "tool",
            subject_id,
            dict(payload),
            ts=now,
        )


__all__ = [
    "ActionResult",
    "ToolContext",
    "ToolDefinition",
    "ToolGate",
    "ToolResult",
]
