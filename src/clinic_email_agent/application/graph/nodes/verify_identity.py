"""Identity verification through the tool gate (S28-S30, D28)."""

from __future__ import annotations

import uuid
from typing import Any

from clinic_email_agent.application.graph.deps import GraphDeps
from clinic_email_agent.application.graph.nodes._common import flags, parsed
from clinic_email_agent.application.graph.state import MailState
from clinic_email_agent.application.graph.traced import NodeFn
from clinic_email_agent.application.ports.llm import ToolCall
from clinic_email_agent.application.tools.models import ToolContext
from clinic_email_agent.domain.enums import IdentityStatus, Intent, RiskFlag
from clinic_email_agent.domain.models import IdentityState
from clinic_email_agent.domain.policy.identity import (
    Factors,
    PatientIdentity,
    PatientLookup,
    extract_factors,
    verify,
)

_PERSONAL_INTENTS = frozenset({Intent.AGENDAR, Intent.REPROGRAMAR, Intent.CANCELAR, Intent.FACTURA})


class _Lookup(PatientLookup):
    def __init__(self, deps: GraphDeps) -> None:
        self._deps = deps

    @staticmethod
    def _identity(record: Any) -> PatientIdentity:
        return PatientIdentity(
            patient_id=record.id,
            cedula=record.cedula,
            birth_date=record.birth_date,
            email=record.email,
            guardian_cedula=record.guardian_cedula,
            guardian_name=record.guardian_name,
        )

    def by_cedula(self, cedula: str) -> PatientIdentity | None:
        record = self._deps.patients.by_cedula(cedula)
        return self._identity(record) if record is not None else None

    def minors_by_guardian_cedula(self, cedula: str) -> list[PatientIdentity]:
        return [
            self._identity(record)
            for record in self._deps.patients.minors_by_guardian_cedula(cedula)
        ]

    def by_email(self, addr: str) -> PatientIdentity | None:
        record = self._deps.patients.by_email(addr)
        return self._identity(record) if record is not None else None


def _state(state: MailState) -> IdentityState:
    raw = state.get("identity")
    if raw:
        return IdentityState.model_validate(raw)
    return IdentityState()


def make(deps: GraphDeps) -> NodeFn:
    """Build the identity node."""

    lookup = _Lookup(deps)

    def node(state: MailState) -> dict[str, Any]:  # noqa: PLR0912
        email = parsed(state)
        text = email.body_new or email.body_text
        for attachment in email.attachments:
            if attachment.text:
                text = f"{text}\n{attachment.text}"
        factors = extract_factors(text, deps.clock.now().date(), deps.settings.synthetic_data)
        current = _state(state)
        thread = deps.threads.get(state["thread"]["thread_id"])
        if thread is not None and current.attempts != thread.verification_attempts:
            current = current.model_copy(update={"attempts": thread.verification_attempts})
        if (
            thread is not None
            and thread.status.value == "locked"
            and current.status is not IdentityStatus.LOCKED
        ):
            current = current.model_copy(
                update={
                    "status": IdentityStatus.LOCKED,
                    "locked_until": thread.locked_until,
                }
            )
        updated = verify(
            factors,
            lookup,
            current,
            deps.clock.now(),
            sender_addr=email.from_.addr,
        )
        new_flags = flags(state)
        thread_id = state["thread"]["thread_id"]
        if updated.status is IdentityStatus.VERIFIED:
            new_flags = [
                value for value in new_flags if value != RiskFlag.IDENTITY_UNVERIFIED.value
            ]
            deps.audit.append(
                f"agent:{state['run_id']}",
                "identity.verified",
                "thread",
                thread_id,
                {
                    "guardian": bool(updated.guardian_of),
                    "sender_matches": "sender_matches_patient_email" in updated.signals,
                },
                ts=deps.clock.now(),
            )
            if updated.patient_id:
                deps.threads.set_patient(thread_id, updated.patient_id)
        elif updated.status is IdentityStatus.FAILED:
            deps.threads.increment_attempts(thread_id)
            deps.audit.append(
                f"agent:{state['run_id']}",
                "identity.failed",
                "thread",
                thread_id,
                {"attempts": updated.attempts},
                ts=deps.clock.now(),
            )
            new_flags = [*new_flags, RiskFlag.IDENTITY_FAILED]
        elif updated.status is IdentityStatus.LOCKED:
            deps.threads.lock_until(thread_id, updated.locked_until or deps.clock.now())
            deps.audit.append(
                f"agent:{state['run_id']}",
                "identity.locked",
                "thread",
                thread_id,
                {"until": updated.locked_until.isoformat() if updated.locked_until else ""},
                ts=deps.clock.now(),
            )
            new_flags = [*new_flags, RiskFlag.IDENTITY_LOCKED]
        elif updated.status is IdentityStatus.UNVERIFIED:
            intent = Intent(str(state.get("intent", {}).get("label", "otro")))
            personal = bool(state.get("intent", {}).get("needs_personal_data", False))
            if personal or intent in _PERSONAL_INTENTS:
                new_flags = [*new_flags, RiskFlag.IDENTITY_UNVERIFIED]
        if "sender_mismatch_other_patient" in updated.signals:
            new_flags = [*new_flags, RiskFlag.SENDER_MISMATCH_OTHER_PATIENT]
        if "sender_not_registered_email" in updated.signals:
            new_flags = [*new_flags, RiskFlag.SENDER_NOT_REGISTERED_EMAIL]
        new_flags = list(dict.fromkeys(new_flags))

        if factors.complete and updated.status is IdentityStatus.VERIFIED:
            _verify_through_gate(deps, state, updated, factors)
        deps.events.publish(
            "identity.checked",
            {"message_id": state["message_id"], "status": updated.status.value},
        )
        return {
            "identity": updated.model_dump(mode="json"),
            "risk_flags": [flag.value for flag in new_flags],
        }

    return node


def _verify_through_gate(
    deps: GraphDeps, state: MailState, identity: IdentityState, factors: Factors
) -> None:
    """Audit the verification through the hidden tool (D28)."""
    ctx = ToolContext(
        run_id=state["run_id"],
        identity=identity,
        clock=deps.clock,
        account_id=state.get("account_id", "sim"),
        tool_call_limit=int(state.get("settings", {}).get("tool_call_limit", 6)),
        settings=dict(state.get("settings", {})),
    )
    call = ToolCall(
        id=str(uuid.uuid4()),
        name="verify_identity",
        args={
            "cedula": factors.cedulas[0],
            "birth_date": factors.birth_dates[0].isoformat(),
        },
    )
    deps.gate.execute(call, ctx, internal=True)


__all__ = ["make"]
