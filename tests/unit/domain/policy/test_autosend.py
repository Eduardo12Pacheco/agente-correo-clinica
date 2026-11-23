"""Auto-send gate: every D27 condition fails with a stable code (S34)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from clinic_email_agent.domain.enums import (
    DataClass,
    Intent,
    Language,
    MailCategory,
    RiskFlag,
    ThreadStatus,
)
from clinic_email_agent.domain.policy.autosend import (
    ELIGIBLE_INTENTS,
    AutoSendContext,
    evaluate_autosend,
)


def base_context(**changes: object) -> AutoSendContext:
    context = AutoSendContext(
        account_auto_send_enabled=True,
        auto_send_paused=False,
        category=MailCategory.REQUEST,
        intent=Intent.PRECIOS,
        needs_personal_data=False,
        intent_confidence=0.95,
        retrieval_confidence=0.90,
        threshold=0.85,
        risk_flags=(),
        draft_max_class=DataClass.P0,
        proposed_actions=0,
        citations=1,
        grounding_ok=True,
        output_filter_ok=True,
        recipients=1,
        attachments=0,
        thread_status=ThreadStatus.BOT,
        auth_failed=False,
        sender_rate_ok=True,
        global_rate_ok=True,
        language=Language.ES,
    )
    return replace(context, **changes)


def failed(**changes: object) -> list[str]:
    return evaluate_autosend(base_context(**changes)).failed


def test_clean_context_passes() -> None:
    verdict = evaluate_autosend(base_context())
    assert verdict.passed is True
    assert verdict.failed == []


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"account_auto_send_enabled": False}, "account_disabled"),
        ({"auto_send_paused": True}, "paused"),
        ({"category": MailCategory.NEWSLETTER}, "category"),
        ({"category": MailCategory.AUTO_REPLY}, "category"),
        ({"intent": Intent.AGENDAR}, "intent_not_eligible"),
        ({"intent": Intent.OTRO}, "intent_not_eligible"),
        ({"needs_personal_data": True}, "needs_personal_data"),
        ({"intent_confidence": 0.70}, "low_confidence"),
        ({"retrieval_confidence": 0.70}, "low_confidence"),
        ({"risk_flags": (RiskFlag.INJECTION_VISIBLE,)}, "risk_flags"),
        ({"draft_max_class": DataClass.P1}, "class_above_p0"),
        ({"draft_max_class": DataClass.P3}, "class_above_p0"),
        ({"proposed_actions": 1}, "proposed_actions"),
        ({"citations": 0}, "no_citation"),
        ({"grounding_ok": False}, "ungrounded"),
        ({"output_filter_ok": False}, "output_blocked"),
        ({"recipients": 2}, "recipients"),
        ({"recipients": 0}, "recipients"),
        ({"attachments": 1}, "attachments"),
        ({"thread_status": ThreadStatus.HUMAN}, "thread_not_bot"),
        ({"thread_status": ThreadStatus.PENDING_APPROVAL}, "thread_not_bot"),
        ({"auth_failed": True}, "auth_failed"),
        ({"sender_rate_ok": False}, "rate_sender"),
        ({"global_rate_ok": False}, "rate_global"),
        ({"language": Language.EN}, "language"),
        ({"language": Language.OTHER}, "language"),
    ],
)
def test_each_failed_condition(changes: dict[str, object], code: str) -> None:
    assert code in failed(**changes)


def test_multiple_failures_are_all_reported() -> None:
    codes = failed(
        category=MailCategory.SPAM,
        intent=Intent.AGENDAR,
        risk_flags=(RiskFlag.PHISHING,),
        citations=0,
        language=Language.EN,
    )
    assert codes == [
        "category",
        "intent_not_eligible",
        "risk_flags",
        "no_citation",
        "language",
    ]


def test_confidence_is_the_minimum_of_intent_and_retrieval() -> None:
    passing = base_context(intent_confidence=0.99, retrieval_confidence=0.86)
    assert evaluate_autosend(passing).passed is True
    failing = base_context(intent_confidence=0.99, retrieval_confidence=0.84)
    assert "low_confidence" in evaluate_autosend(failing).failed


def test_threshold_boundary_is_inclusive() -> None:
    assert evaluate_autosend(base_context(intent_confidence=0.85, retrieval_confidence=0.9)).passed
    assert (
        "low_confidence"
        in evaluate_autosend(base_context(intent_confidence=0.849, retrieval_confidence=0.9)).failed
    )


def test_eligible_intents_are_the_d27_set() -> None:
    assert {
        Intent.PRECIOS,
        Intent.SEGUROS_REEMBOLSO,
        Intent.INFORMACION_GENERAL,
    } == ELIGIBLE_INTENTS
    assert evaluate_autosend(base_context(intent=Intent.SEGUROS_REEMBOLSO)).passed
    assert evaluate_autosend(base_context(intent=Intent.INFORMACION_GENERAL)).passed


def test_verdict_is_frozen_and_reports_passed() -> None:
    verdict = evaluate_autosend(base_context())
    assert verdict.passed is True
    with pytest.raises(ValueError, match="frozen"):
        verdict.passed = False  # type: ignore[misc]


def test_empty_risk_flags_only() -> None:
    assert evaluate_autosend(base_context(risk_flags=())).passed
    assert not evaluate_autosend(base_context(risk_flags=(RiskFlag.EMPTY_BODY,))).passed


def test_attachments_and_proposed_actions_are_counts() -> None:
    assert evaluate_autosend(base_context(attachments=0, proposed_actions=0)).passed
    assert evaluate_autosend(base_context(attachments=2, proposed_actions=2)).passed is False
