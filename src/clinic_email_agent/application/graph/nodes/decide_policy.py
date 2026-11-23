"""Policy decision R01-R14 over the graph state (D27)."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from clinic_email_agent.application.graph.deps import GraphDeps
from clinic_email_agent.application.graph.nodes._common import (
    flags,
    intent_value,
    parsed,
    policy_dict,
)
from clinic_email_agent.application.graph.state import MailState
from clinic_email_agent.application.graph.traced import NodeFn
from clinic_email_agent.application.ports.repositories import AnalysisRecord
from clinic_email_agent.domain.enums import (
    DataClass,
    IdentityStatus,
    Intent,
    Language,
    MailCategory,
    ThreadStatus,
)
from clinic_email_agent.domain.models import IdentityState
from clinic_email_agent.domain.policy.autosend import AutoSendContext, evaluate_autosend
from clinic_email_agent.domain.policy.decision import DecisionContext, decide


def make(deps: GraphDeps) -> NodeFn:
    """Build the policy decision node."""

    def node(state: MailState) -> dict[str, Any]:
        email = parsed(state)
        settings = state.get("settings", {})
        now = deps.clock.now()
        sender_hash = f"raw:{email.from_.addr.lower()}"
        sender_count = deps.auto_send_log.count_since(
            sender_hash, "auto", now - timedelta(hours=24)
        )
        global_count = deps.auto_send_log.count_since_any("auto", now - timedelta(hours=1))
        security = state.get("security", {})
        auth = security.get("auth", {})
        auth_failed = any(value == "fail" for value in auth.values())
        intent = Intent(intent_value(state))
        identity = IdentityState.model_validate(state.get("identity", {}))
        draft = state.get("draft", {})
        flags_tuple = tuple(flags(state))
        confidence = min(
            float(state.get("intent", {}).get("confidence", 0.0)),
            float(state.get("facts", {}).get("retrieval_confidence", 0.0)),
        )
        autosend = evaluate_autosend(
            AutoSendContext(
                account_auto_send_enabled=bool(settings.get("account_auto_send_enabled", True)),
                auto_send_paused=not bool(settings.get("auto_send_enabled", True)),
                category=MailCategory(str(security.get("category", "request"))),
                intent=intent,
                needs_personal_data=bool(state.get("intent", {}).get("needs_personal_data", False)),
                intent_confidence=float(state.get("intent", {}).get("confidence", 0.0)),
                retrieval_confidence=float(state.get("facts", {}).get("retrieval_confidence", 0.0)),
                threshold=float(settings.get("auto_send_threshold", 0.85)),
                risk_flags=flags_tuple,
                draft_max_class=DataClass[str(draft.get("max_class", "P0"))],
                proposed_actions=len(state.get("proposed_actions", [])),
                citations=len(draft.get("citations", [])),
                grounding_ok="ungrounded_fact" not in [flag.value for flag in flags_tuple],
                output_filter_ok="output_blocked" not in [flag.value for flag in flags_tuple],
                recipients=len(email.to) + len(email.cc),
                attachments=len(email.attachments),
                thread_status=ThreadStatus(str(state.get("thread", {}).get("status", "bot"))),
                auth_failed=auth_failed,
                sender_rate_ok=sender_count < int(settings.get("autosend_per_sender_24h", 3)),
                global_rate_ok=global_count < int(settings.get("autosend_per_hour", 30)),
                language=Language(str(state.get("language", "es"))),
            )
        )
        decision = decide(
            DecisionContext(
                category=MailCategory(str(security.get("category", "request"))),
                thread_status=ThreadStatus(str(state.get("thread", {}).get("status", "bot"))),
                flags=flags_tuple,
                intent=intent,
                identity_status=identity.status,
                proposed_actions=len(state.get("proposed_actions", [])),
                draft_classes=(DataClass[str(draft.get("max_class", "P0"))],),
                language=Language(str(state.get("language", "es"))),
                autosend=autosend,
                sender_addr=email.from_.addr,
                auth_failed=auth_failed,
                ack_enabled=bool(settings.get("ack_enabled", True)),
            )
        )
        ticket = state.get("ticket", {})
        if (
            ticket.get("id")
            and decision.ticket_kind is not None
            and (decision.ticket_kind.value != "general" or decision.priority.value != "normal")
        ):
            deps.tickets.set_classification(
                str(ticket["id"]), kind=decision.ticket_kind, priority=decision.priority
            )
        deps.analyses.create(
            AnalysisRecord(
                id=str(uuid.uuid4()),
                message_id=state["message_id"],
                language=str(state.get("language", "es")),
                category=str(security.get("category", "request")),
                intent=intent.value,
                intent_confidence=float(state.get("intent", {}).get("confidence", 0.0)),
                intent_source=str(state.get("intent", {}).get("source", "rule")),
                risk_flags=flags_tuple,
                security=dict(security),
                entities=dict(state.get("entities", {})),
                identity=dict(state.get("identity", {})),
                policy=policy_dict(decision),
                created_at=now,
            )
        )
        deps.audit.append(
            f"agent:{state['run_id']}",
            "policy.decision",
            "message",
            state["message_id"],
            {
                "outcome": decision.outcome.value,
                "rule_id": decision.rule_id,
                "reasons": decision.reasons,
                "risk_level": decision.risk_level.value,
                "autosend_failed": autosend.failed,
                "confidence": round(confidence, 2),
            },
            ts=now,
        )
        deps.events.publish(
            "policy.decided",
            {
                "message_id": state["message_id"],
                "outcome": decision.outcome.value,
                "rule_id": decision.rule_id,
                "reasons": list(decision.reasons),
            },
        )
        thread_status = state.get("thread", {}).get("status", "bot")
        if (
            decision.outcome.value == "handoff"
            and thread_status != "locked"
            and identity.status is not IdentityStatus.LOCKED
        ):
            deps.threads.set_status(state["thread"]["thread_id"], ThreadStatus.HUMAN)
        return {"policy": policy_dict(decision)}

    return node


def route(state: MailState) -> str:
    """Route to the auto-send terminal or the draft approval queue."""
    outcome = str(state.get("policy", {}).get("outcome", "queue"))
    return "send_auto" if outcome == "auto_send" else "queue_draft"


__all__ = ["make", "route"]
