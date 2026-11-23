"""Injection containment: record findings and keep untrusted text out of prompts (S21)."""

from __future__ import annotations

from typing import Any

from clinic_email_agent.application.graph.deps import GraphDeps
from clinic_email_agent.application.graph.nodes._common import evidence, parsed
from clinic_email_agent.application.graph.state import MailState
from clinic_email_agent.application.graph.traced import NodeFn
from clinic_email_agent.domain.enums import RiskFlag
from clinic_email_agent.domain.security.injection import detect_injection


def make(deps: GraphDeps) -> NodeFn:
    """Build the injection detection node."""

    def node(state: MailState) -> dict[str, Any]:
        email = parsed(state)
        findings = detect_injection(email)
        flags = list(state.get("risk_flags", []))
        for finding in findings:
            if finding.source == "hidden":
                flags = (
                    [*flags, RiskFlag.INJECTION_HIDDEN.value]
                    if RiskFlag.INJECTION_HIDDEN.value not in flags
                    else flags
                )
            elif finding.severity in {"medium", "high"} and finding.source in {
                "body_new",
                "subject",
                "attachment",
            }:
                flags = (
                    [*flags, RiskFlag.INJECTION_VISIBLE.value]
                    if RiskFlag.INJECTION_VISIBLE.value not in flags
                    else flags
                )
            deps.audit.append(
                f"agent:{state['run_id']}",
                "guardrail.injection",
                "message",
                state["message_id"],
                {
                    "kind": finding.kind,
                    "severity": finding.severity,
                    "source": finding.source,
                    "evidence": evidence(finding.evidence),
                },
                ts=deps.clock.now(),
            )
        return {"risk_flags": flags}

    return node


__all__ = ["make"]
