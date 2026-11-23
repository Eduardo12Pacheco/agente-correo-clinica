"""Language, intent and guardrail classification (S23-S27, D26)."""

from __future__ import annotations

import json
from datetime import datetime, time, timedelta
from typing import Any

from clinic_email_agent.application.graph.deps import GraphDeps
from clinic_email_agent.application.graph.nodes._common import (
    flags,
    parsed,
)
from clinic_email_agent.application.graph.state import MailState
from clinic_email_agent.application.graph.traced import NodeFn
from clinic_email_agent.application.ports.llm import ChatMessage
from clinic_email_agent.application.prompts.es import system_prompt, untrusted_block
from clinic_email_agent.domain.clock import ensure_aware
from clinic_email_agent.domain.dates_es import parse_dates_es
from clinic_email_agent.domain.enums import (
    Intent,
    Language,
    Priority,
    RiskFlag,
    SlaState,
    TicketKind,
)
from clinic_email_agent.domain.intent_rules import (
    RuleIntentClassifier,
    needs_personal_data,
)
from clinic_email_agent.domain.language import detect_language
from clinic_email_agent.domain.policy.guardrails import (
    detect_emergency,
    detect_medical_advice,
    detect_p3_request,
    detect_privacy_request,
)

_CLASSIFY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "intent": {"type": "string"},
        "language": {"type": "string"},
        "confidence": {"type": "number"},
        "needs_personal_data": {"type": "boolean"},
    },
    "required": ["intent", "language", "confidence"],
    "additionalProperties": False,
}

_MIN_CONFIDENCE = 0.50

_PERSONAL_INTENTS = frozenset(
    {
        Intent.AGENDAR,
        Intent.REPROGRAMAR,
        Intent.CANCELAR,
        Intent.FACTURA,
    }
)


def _llm_label(deps: GraphDeps, text: str, nonce: str) -> tuple[Intent | None, float, bool]:
    try:
        result = deps.llm.invoke(
            [
                ChatMessage(role="system", content=system_prompt("classify")),
                ChatMessage(role="user", content=untrusted_block(text, nonce)),
            ],
            json_schema=_CLASSIFY_SCHEMA,
        )
    except Exception:
        return None, 0.0, False
    payload = result.parsed
    if payload is None:
        try:
            payload = json.loads(result.content)
        except (json.JSONDecodeError, TypeError):
            return None, 0.0, False
    if not isinstance(payload, dict):
        return None, 0.0, False
    raw_intent = str(payload.get("intent", ""))
    try:
        label = Intent(raw_intent)
    except ValueError:
        return None, 0.0, False
    try:
        confidence = float(payload.get("confidence", 0.0))
    except (TypeError, ValueError):
        confidence = 0.0
    personal = bool(payload.get("needs_personal_data", False))
    return label, max(0.0, min(1.0, confidence)), personal


def make(deps: GraphDeps) -> NodeFn:  # noqa: PLR0915 - one explicit branch per guardrail
    """Build the classification node."""

    classifier = RuleIntentClassifier()

    def node(state: MailState) -> dict[str, Any]:  # noqa: PLR0912, PLR0915
        email = parsed(state)
        text = email.body_new or email.body_text
        nonce = state["nonce"]
        rule = classifier.classify(text)
        language = detect_language(text)
        llm_label, llm_confidence, llm_personal = _llm_label(deps, text, nonce)
        if rule.label is not None and llm_label is rule.label:
            label, confidence, source = rule.label, 0.95, "agreement"
        elif rule.label is not None:
            label = rule.label
            confidence = (
                min(llm_confidence, 0.60) if llm_label is not None else min(0.80, rule.score / 3)
            )
            source = "rule"
        elif llm_label is not None:
            label, confidence, source = llm_label, min(llm_confidence, 0.80), "llm"
        else:
            label, confidence, source = Intent.OTRO, 0.0, "fallback"
        if confidence < _MIN_CONFIDENCE:
            label = Intent.OTRO
            confidence = min(confidence, 0.49)
        personal = needs_personal_data(text) or llm_personal

        emergency = detect_emergency(text)
        if emergency is not None:
            label = Intent.EMERGENCIA
            confidence = max(confidence, 0.95)
            source = "rule"
        new_flags = [flag.value for flag in flags(state)]
        if confidence < _MIN_CONFIDENCE:
            new_flags = list(dict.fromkeys([*new_flags, RiskFlag.LOW_CONFIDENCE.value]))
        if language is not Language.ES:
            new_flags = list(dict.fromkeys([*new_flags, RiskFlag.LANGUAGE_UNSUPPORTED.value]))
        if emergency is not None:
            new_flags = list(dict.fromkeys([*new_flags, RiskFlag.EMERGENCY.value]))
        p3 = detect_p3_request(text)
        if p3 is not None:
            new_flags = list(dict.fromkeys([*new_flags, RiskFlag.P3_REQUEST.value]))
        if detect_privacy_request(text) is not None:
            new_flags = list(dict.fromkeys([*map(str, new_flags), RiskFlag.PRIVACY_REQUEST.value]))
        medical = detect_medical_advice(text)
        if medical is not None:
            new_flags = list(dict.fromkeys([*new_flags, RiskFlag.MEDICAL_ADVICE_REQUEST.value]))

        if label in {Intent.CANCELAR, Intent.REPROGRAMAR}:
            now = deps.clock.now()
            for parsed_date in parse_dates_es(text, now):
                when = datetime.combine(
                    parsed_date.date,
                    parsed_date.time or time(0, 0),
                    tzinfo=now.tzinfo,
                )
                if timedelta(0) <= when - now <= timedelta(hours=24):
                    new_flags = list(dict.fromkeys([*new_flags, RiskFlag.HIGH_RISK_ACTION.value]))
                    break

        personal_flow = personal or label in _PERSONAL_INTENTS
        if (
            personal_flow
            and state.get("identity", {}).get("status") in {None, "not_requested"}
            and label not in {Intent.EMERGENCIA, Intent.PRIVACIDAD_LOPDP}
        ):
            new_flags = list(dict.fromkeys([*new_flags, RiskFlag.IDENTITY_UNVERIFIED.value]))

        ticket = dict(state.get("ticket", {}))
        if emergency is not None and ticket.get("id"):
            received_at = ensure_aware(datetime.fromisoformat(state["received_at"]))
            due = received_at + timedelta(
                minutes=int(state.get("settings", {}).get("sla_emergency_minutes", 15))
            )
            deps.tickets.set_sla(ticket["id"], due, SlaState.ON_TIME)
            deps.tickets.set_classification(
                ticket["id"], kind=TicketKind.EMERGENCY, priority=Priority.URGENT
            )
            ticket.update(
                {
                    "sla_due_at": due.isoformat(),
                    "kind": TicketKind.EMERGENCY.value,
                    "priority": Priority.URGENT.value,
                }
            )

        intent_payload = {
            "label": label.value,
            "confidence": round(confidence, 2),
            "source": source,
            "rule_label": rule.label.value if rule.label else None,
            "llm_label": llm_label.value if llm_label else None,
            "needs_personal_data": personal,
        }
        deps.audit.append(
            f"agent:{state['run_id']}",
            "intent.classified",
            "message",
            state["message_id"],
            {
                "intent": label.value,
                "confidence": round(confidence, 2),
                "source": source,
                "language": language.value,
                "guardrails": [
                    code
                    for code, hit in (
                        ("emergency", emergency),
                        ("p3_request", p3),
                        ("medical_advice", medical),
                    )
                    if hit is not None
                ],
            },
            ts=deps.clock.now(),
        )
        deps.events.publish(
            "intent.classified",
            {
                "message_id": state["message_id"],
                "intent": label.value,
                "language": language.value,
                "confidence": round(confidence, 2),
                "source": source,
            },
        )
        return {
            "language": language.value,
            "intent": intent_payload,
            "risk_flags": new_flags,
            "ticket": ticket,
        }

    return node


__all__ = ["make"]
