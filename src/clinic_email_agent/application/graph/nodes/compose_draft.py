"""Compose the Spanish draft: envelope, citations, output filter and grounding (D29, D30)."""

from __future__ import annotations

from typing import Any

from clinic_email_agent.application.graph.deps import GraphDeps
from clinic_email_agent.application.graph.nodes._common import parsed
from clinic_email_agent.application.graph.state import MailState
from clinic_email_agent.application.graph.traced import NodeFn
from clinic_email_agent.application.prompts.es import render_envelope
from clinic_email_agent.application.services.ack import reply_subject
from clinic_email_agent.domain.enums import DataClass, RiskFlag
from clinic_email_agent.domain.models import Citation, IdentityState
from clinic_email_agent.domain.policy.grounding import check_grounding


def _merge(flags: list[str], flag: RiskFlag) -> list[str]:
    return [*flags, flag.value] if flag.value not in flags else flags


def _greeting_name(
    deps: GraphDeps, email: Any, identity: IdentityState, patient: Any
) -> str | None:
    """Only use a name the session is allowed to reveal (S32, D30).

    Verified patients keep their full name. For unverified senders the display
    name is used only when it is not a registered patient's P1 value; otherwise
    the neutral greeting keeps the reply P0 and auto-sendable.
    """
    if patient is not None and identity.status.value == "verified":
        return str(patient.full_name)
    candidate = str(email.from_.name or "").strip()
    if not candidate:
        return None
    registered = deps.patients.by_email(email.from_.addr)
    if registered is not None and candidate.casefold() == str(registered.full_name).casefold():
        return None
    return candidate


def make(deps: GraphDeps) -> NodeFn:
    """Build the draft composition node."""

    def node(state: MailState) -> dict[str, Any]:
        email = parsed(state)
        identity = IdentityState.model_validate(state.get("identity", {}))
        draft = dict(state.get("draft", {}))
        citations = [Citation.model_validate(item) for item in draft.get("citations", [])]
        patient = None
        if identity.patient_id:
            patient = deps.patients.by_id(identity.patient_id)
        elif identity.guardian_of:
            patient = deps.patients.by_id(identity.guardian_of)
        name = _greeting_name(deps, email, identity, patient)
        body = render_envelope(name, str(draft.get("body_text", "")), citations)
        ticket = str(state.get("ticket", {}).get("number", ""))
        subject = reply_subject(email.subject, ticket) if ticket else f"Re: {email.subject}"
        clearance = deps.clearance(patient_id=identity.patient_id, guardian_of=identity.guardian_of)
        verdict = deps.output_filter.check(body, clearance=clearance)
        new_flags = list(state.get("risk_flags", []))
        if len(email.to) + len(email.cc) > 1:
            new_flags = _merge(new_flags, RiskFlag.MULTIPLE_RECIPIENTS)
        if not verdict.allowed:
            body = verdict.safe_body
            new_flags = _merge(new_flags, RiskFlag.OUTPUT_BLOCKED)
            deps.audit.append(
                f"agent:{state['run_id']}",
                "policy.blocked_output",
                "message",
                state["message_id"],
                {"codes": [violation.code for violation in verdict.violations]},
                ts=deps.clock.now(),
            )
            deps.events.publish(
                "policy.blocked_output",
                {
                    "message_id": state["message_id"],
                    "codes": [violation.code for violation in verdict.violations],
                },
            )
        facts = dict(state.get("facts", {}))
        allowed = deps.allowed_facts(
            [str(facts.get("allowed_text", "")), *[citation.snippet for citation in citations]]
        )
        ungrounded = check_grounding(body, allowed)
        if ungrounded:
            new_flags = _merge(new_flags, RiskFlag.UNGROUNDED_FACT)
        return {
            "draft": {
                **draft,
                "subject": subject,
                "body_text": body,
                "citations": [citation.model_dump(mode="json") for citation in citations],
                "max_class": DataClass.P0.code,
                "ungrounded": [item.model_dump(mode="json") for item in ungrounded],
            },
            "risk_flags": new_flags,
        }

    return node


__all__ = ["make"]
