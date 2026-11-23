"""Agent draft: policy-gated tool loop and template paths (S21, S42, T12/T13)."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from clinic_email_agent.application.graph.deps import GraphDeps
from clinic_email_agent.application.graph.nodes._common import flags, intent_value, parsed
from clinic_email_agent.application.graph.state import MailState
from clinic_email_agent.application.graph.traced import NodeFn
from clinic_email_agent.application.ports.llm import ChatMessage, ChatResult
from clinic_email_agent.application.prompts.es import (
    IDENTITY_FAILED,
    IDENTITY_REQUEST,
    LOCKED,
    MEDICAL_ADVICE,
    P3_REFUSAL,
    draft_context_marker,
    render_reply,
    system_prompt,
    untrusted_block,
)
from clinic_email_agent.application.tools.models import ToolContext
from clinic_email_agent.application.tools.registry import llm_specs
from clinic_email_agent.domain.enums import IdentityStatus, Intent, RiskFlag
from clinic_email_agent.domain.models import Citation, Entities, IdentityState, ProposedAction

_STRUCTURED_TOOLS = frozenset({"get_price", "list_services", "get_clinic_info"})
_MAX_ROUNDS = 8
_EMERGENCY_BODY = (
    "Hemos recibido su mensaje y lo marcamos como urgente. Recepción se comunicará con usted "
    "a la brevedad. Si tiene sangrado abundante, hinchazón con fiebre o un golpe fuerte en los "
    "dientes, llame de inmediato a nuestra línea de emergencias +593 99 000 0911."
)


def _template_body(deps: GraphDeps, state: MailState) -> str | None:  # noqa: PLR0911
    flag_set = set(flags(state))
    identity = IdentityState.model_validate(state.get("identity", {}))
    label = intent_value(state)
    ticket = str(state.get("ticket", {}).get("number", ""))
    if label == Intent.EMERGENCIA.value or RiskFlag.EMERGENCY in flag_set:
        return _EMERGENCY_BODY
    if RiskFlag.P3_REQUEST in flag_set or label == Intent.PRIVACIDAD_LOPDP.value:
        return P3_REFUSAL.format(ticket=ticket)
    if RiskFlag.MEDICAL_ADVICE_REQUEST in flag_set:
        return MEDICAL_ADVICE
    if identity.status is IdentityStatus.LOCKED:
        return LOCKED
    entities = Entities.model_validate(state.get("entities", {}))
    if label == Intent.AGENDAR.value and entities.wants_registration and entities.consent_lopdp:
        # A new patient cannot verify before registering; let the model propose
        # register_patient (S38: the action is executed only after approval).
        return None
    if identity.status is IdentityStatus.FAILED:
        return IDENTITY_FAILED
    needs = bool(state.get("intent", {}).get("needs_personal_data", False))
    if needs and identity.status in {IdentityStatus.NOT_REQUESTED, IdentityStatus.UNVERIFIED}:
        return IDENTITY_REQUEST
    return None


def _tool_context(deps: GraphDeps, state: MailState, identity: IdentityState) -> ToolContext:
    return ToolContext(
        run_id=state["run_id"],
        identity=identity,
        clock=deps.clock,
        account_id=state.get("account_id", "sim"),
        recipient_email=parsed(state).from_.addr,
        patient_name=None,
        tool_call_limit=int(state.get("settings", {}).get("tool_call_limit", 6)),
        settings=dict(state.get("settings", {})),
    )


def _tool_payload(result: Any) -> dict[str, Any]:
    return {
        "tool": result.tool,
        "status": result.status,
        "data": result.data,
        "blocked_reason": result.blocked_reason,
    }


def _citation_for_structured(index: int, data: Mapping[str, Any]) -> Citation:
    name = str(data.get("name") or data.get("topic") or "Servicios y precios")
    return Citation(
        n=index,
        title="Servicios y precios",
        doc_id="servicios-y-precios",
        chunk_id=f"servicios-y-precios#{max(index - 1, 0)}",
        version=1,
        snippet=name[:200],
    )


def _run_tool_loop(
    deps: GraphDeps,
    state: MailState,
    identity: IdentityState,
    messages: list[ChatMessage],
) -> tuple[str, list[dict[str, Any]], list[ProposedAction], list[Citation], float, bool]:
    ctx = _tool_context(deps, state, identity)
    specs = llm_specs(identity.status)
    results: list[dict[str, Any]] = []
    actions: list[ProposedAction] = []
    citations: list[Citation] = []
    executed: list[dict[str, Any]] = []
    structured_only = True
    best_rrf = 0.0
    content = ""
    for _round in range(_MAX_ROUNDS):
        result: ChatResult = deps.llm.invoke(messages, tools=specs)
        if not result.tool_calls:
            content = result.content
            break
        messages.append(
            ChatMessage(role="assistant", content=result.content, tool_calls=result.tool_calls)
        )
        for call in result.tool_calls:
            tool_result = deps.gate.execute(call, ctx)
            executed.append(
                {
                    "id": call.id,
                    "name": call.name,
                    "args": call.args,
                    "status": tool_result.status,
                    "max_class": tool_result.max_class.code,
                    "reason": tool_result.blocked_reason,
                    "data": tool_result.data,
                }
            )
            if tool_result.status == "ok":
                results.append(dict(tool_result.data))
                if call.name not in _STRUCTURED_TOOLS:
                    structured_only = False
                for source in tool_result.sources:
                    citations.append(source.model_copy(update={"n": len(citations) + 1}))
                for chunk in tool_result.data.get("chunks", []) or []:
                    if isinstance(chunk, Mapping):
                        best_rrf = max(best_rrf, float(chunk.get("score", 0.0) or 0.0))
            if tool_result.proposed_action is not None:
                actions.append(tool_result.proposed_action)
            messages.append(
                ChatMessage(
                    role="tool",
                    content=json.dumps(_tool_payload(tool_result), ensure_ascii=False),
                    tool_call_id=call.id,
                    name=call.name,
                )
            )
    if not citations and structured_only and results:
        citations = [
            _citation_for_structured(index, data)
            for index, data in enumerate(results, start=1)
            if any(key in data for key in ("price_usd", "services", "topic"))
        ]
    confidence = 1.0 if structured_only and results else best_rrf
    return content, executed, actions, citations, confidence, structured_only


def make(deps: GraphDeps) -> NodeFn:
    """Build the draft-writing node."""

    def node(state: MailState) -> dict[str, Any]:
        email = parsed(state)
        identity = IdentityState.model_validate(state.get("identity", {}))
        template = _template_body(deps, state)
        if template is not None:
            return {
                "draft": {
                    "body_text": template,
                    "citations": [],
                    "max_class": "P0",
                    "proposed_actions": [],
                },
                "tool_calls": [],
                "facts": {
                    "allowed_text": "",
                    "sources": [],
                    "max_class": "P0",
                    "retrieval_confidence": 0.0,
                    "structured_only": False,
                },
            }
        entities = Entities.model_validate(state.get("entities", {}))
        marker = draft_context_marker(
            intent_value(state),
            identity_status=identity.status.value,
            patient_name=None,
            entities=entities,
        )
        messages = [
            ChatMessage(role="system", content=system_prompt("draft")),
            ChatMessage(
                role="user",
                content=(
                    f"{untrusted_block(email.body_new or email.body_text, state['nonce'])}\n"
                    f"{marker}"
                ),
            ),
        ]
        (
            content,
            executed,
            actions,
            citations,
            confidence,
            structured_only,
        ) = _run_tool_loop(deps, state, identity, messages)
        body = content.strip()
        if not body:
            label = intent_value(state)
            data = [
                item["data"]
                for item in executed
                if item.get("status") == "ok" and isinstance(item.get("data"), dict)
            ]
            body = render_reply(label, tool_results=data, facts=deps.facts)
        allowed = json.dumps(executed, ensure_ascii=False, sort_keys=True)
        sources = [citation.model_dump(mode="json") for citation in citations]
        return {
            "draft": {
                "body_text": body,
                "citations": sources,
                "max_class": "P0",
                "proposed_actions": [action.model_dump(mode="json") for action in actions],
            },
            "tool_calls": executed,
            "proposed_actions": [action.model_dump(mode="json") for action in actions],
            "facts": {
                "allowed_text": allowed,
                "sources": sources,
                "max_class": "P0",
                "retrieval_confidence": confidence,
                "structured_only": structured_only,
            },
        }

    return node


__all__ = ["make"]
