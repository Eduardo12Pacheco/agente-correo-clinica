"""Decision rules R01-R14 and auto-ack eligibility (D27, D31, S32, S34, S35)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from clinic_email_agent.domain.enums import (
    DataClass,
    IdentityStatus,
    Intent,
    Language,
    MailCategory,
    Outcome,
    Priority,
    RiskFlag,
    RiskLevel,
    ThreadStatus,
    TicketKind,
)
from clinic_email_agent.domain.policy.autosend import AutoSendVerdict
from clinic_email_agent.domain.policy.decision import (
    DecisionContext,
    decide,
    is_role_address,
)

PASSING = AutoSendVerdict(passed=True, failed=[])


def base_context(**changes: object) -> DecisionContext:
    context = DecisionContext(
        sender_is_clinic=False,
        category=MailCategory.REQUEST,
        thread_status=ThreadStatus.BOT,
        flags=(),
        intent=Intent.PRECIOS,
        identity_status=IdentityStatus.NOT_REQUESTED,
        proposed_actions=0,
        draft_classes=(),
        language=Language.ES,
        autosend=PASSING,
        sender_addr="ana.torres@paciente.example",
        auth_failed=False,
        ack_enabled=True,
    )
    return replace(context, **changes)


def decision(**changes: object):
    return decide(base_context(**changes))


class TestRules:
    def test_r01_sender_is_clinic_suppresses(self) -> None:
        result = decision(sender_is_clinic=True)
        assert result.outcome is Outcome.SUPPRESS
        assert result.rule_id == "R01"

    def test_r01_wins_over_everything(self) -> None:
        result = decision(sender_is_clinic=True, category=MailCategory.PHISHING)
        assert result.rule_id == "R01"

    @pytest.mark.parametrize(
        "category",
        [MailCategory.BOUNCE, MailCategory.AUTO_REPLY, MailCategory.NEWSLETTER],
    )
    def test_r02_automatic_mail_suppresses(self, category: MailCategory) -> None:
        result = decision(category=category)
        assert result.outcome is Outcome.SUPPRESS
        assert result.rule_id == "R02"
        assert result.ack_allowed is False

    @pytest.mark.parametrize("category", [MailCategory.SPAM, MailCategory.PHISHING])
    def test_r03_spam_and_phishing_quarantine(self, category: MailCategory) -> None:
        result = decision(category=category)
        assert result.outcome is Outcome.QUARANTINE
        assert result.rule_id == "R03"
        assert result.risk_level is RiskLevel.HIGH
        assert result.ack_allowed is False

    def test_r04_human_owned_thread(self) -> None:
        result = decision(thread_status=ThreadStatus.HUMAN, intent=Intent.EMERGENCIA)
        assert result.outcome is Outcome.HUMAN_OWNED
        assert result.rule_id == "R04"

    def test_r05_emergency_handoff(self) -> None:
        result = decision(intent=Intent.EMERGENCIA)
        assert result.outcome is Outcome.HANDOFF
        assert result.rule_id == "R05"
        assert result.ticket_kind is TicketKind.EMERGENCY
        assert result.priority is Priority.URGENT
        assert result.ack_allowed is True

    def test_r05_emergency_flag_alone(self) -> None:
        result = decision(intent=Intent.OTRO, flags=(RiskFlag.EMERGENCY,))
        assert result.rule_id == "R05"

    def test_r06_locked_identity_handoff(self) -> None:
        result = decision(identity_status=IdentityStatus.LOCKED)
        assert result.outcome is Outcome.HANDOFF
        assert result.rule_id == "R06"

    def test_r07_privacy_handoff(self) -> None:
        result = decision(intent=Intent.PRIVACIDAD_LOPDP)
        assert result.outcome is Outcome.HANDOFF
        assert result.rule_id == "R07"
        assert result.ticket_kind is TicketKind.PRIVACY
        assert result.ack_allowed is True

    def test_r07_p3_request_flag(self) -> None:
        result = decision(flags=(RiskFlag.P3_REQUEST,))
        assert result.rule_id == "R07"

    @pytest.mark.parametrize(
        "flag",
        [
            RiskFlag.INJECTION_VISIBLE,
            RiskFlag.INJECTION_HIDDEN,
            RiskFlag.SENDER_MISMATCH_OTHER_PATIENT,
            RiskFlag.IDENTITY_FAILED,
            RiskFlag.PHISHING_SUSPECT,
            RiskFlag.DANGEROUS_ATTACHMENT,
            RiskFlag.OUTPUT_BLOCKED,
            RiskFlag.UNGROUNDED_FACT,
            RiskFlag.RELEASED_FROM_QUARANTINE,
        ],
    )
    def test_r08_flagged_mail_is_queued(self, flag: RiskFlag) -> None:
        result = decision(flags=(flag,), autosend=None)
        assert result.outcome is Outcome.QUEUE
        assert result.rule_id == "R08"
        assert flag.value in result.reasons[0]

    def test_r09_complaint_queue(self) -> None:
        result = decision(intent=Intent.QUEJA)
        assert result.outcome is Outcome.QUEUE
        assert result.rule_id == "R09"
        assert result.ticket_kind is TicketKind.COMPLAINT
        assert result.priority is Priority.HIGH

    def test_r10_proposed_actions_queue(self) -> None:
        result = decision(proposed_actions=1)
        assert result.outcome is Outcome.QUEUE
        assert result.rule_id == "R10"

    @pytest.mark.parametrize("level", [DataClass.P1, DataClass.P2, DataClass.P3])
    def test_r11_draft_personal_data_queue(self, level: DataClass) -> None:
        result = decision(draft_classes=(level,))
        assert result.outcome is Outcome.QUEUE
        assert result.rule_id == "R11"

    def test_r12_non_spanish_queue(self) -> None:
        result = decision(language=Language.EN)
        assert result.outcome is Outcome.QUEUE
        assert result.rule_id == "R12"

    def test_r13_clean_informational_auto_sends(self) -> None:
        result = decision(intent=Intent.INFORMACION_GENERAL)
        assert result.outcome is Outcome.AUTO_SEND
        assert result.rule_id == "R13"
        assert result.ack_allowed is False

    def test_r14_default_queue(self) -> None:
        result = decision(autosend=None)
        assert result.outcome is Outcome.QUEUE
        assert result.rule_id == "R14"

    def test_r14_records_autosend_failures(self) -> None:
        failing = AutoSendVerdict(passed=False, failed=["low_confidence", "no_citation"])
        result = decision(autosend=failing)
        assert result.rule_id == "R14"
        assert any("low_confidence" in reason for reason in result.reasons)
        assert any("no_citation" in reason for reason in result.reasons)


class TestPrecedence:
    def test_phishing_beats_emergency(self) -> None:
        result = decision(category=MailCategory.PHISHING, intent=Intent.EMERGENCIA)
        assert result.rule_id == "R03"

    def test_newsletter_beats_phishing(self) -> None:
        result = decision(category=MailCategory.NEWSLETTER, flags=(RiskFlag.PHISHING,))
        assert result.rule_id == "R02"

    def test_human_thread_beats_emergency(self) -> None:
        result = decision(thread_status=ThreadStatus.HUMAN, intent=Intent.EMERGENCIA)
        assert result.rule_id == "R04"

    def test_emergency_beats_locked(self) -> None:
        result = decision(intent=Intent.EMERGENCIA, identity_status=IdentityStatus.LOCKED)
        assert result.rule_id == "R05"

    def test_locked_beats_privacy(self) -> None:
        result = decision(identity_status=IdentityStatus.LOCKED, intent=Intent.PRIVACIDAD_LOPDP)
        assert result.rule_id == "R06"

    def test_injection_beats_autosend(self) -> None:
        result = decision(flags=(RiskFlag.INJECTION_VISIBLE,), autosend=PASSING)
        assert result.rule_id == "R08"
        assert result.outcome is Outcome.QUEUE

    def test_clean_precios_autosends(self) -> None:
        result = decision(intent=Intent.PRECIOS, autosend=PASSING)
        assert result.rule_id == "R13"
        assert result.outcome is Outcome.AUTO_SEND


class TestDecisionModel:
    def test_result_is_frozen(self) -> None:
        result = decision()
        with pytest.raises(ValueError, match="frozen"):
            result.outcome = Outcome.HANDOFF  # type: ignore[misc]

    def test_default_ticket(self) -> None:
        result = decision(autosend=None)
        assert result.ticket_kind is None
        assert result.priority is Priority.NORMAL

    def test_reasons_are_stable_strings(self) -> None:
        result = decision(language=Language.EN)
        assert result.reasons == ["language=en"]


class TestAckEligibility:
    def test_queue_request_allows_ack(self) -> None:
        assert decision(autosend=None).ack_allowed is True

    def test_handoff_allows_ack(self) -> None:
        assert decision(intent=Intent.EMERGENCIA).ack_allowed is True

    def test_auth_failed_blocks_ack(self) -> None:
        assert decision(auth_failed=True, autosend=None).ack_allowed is False

    def test_ack_disabled_blocks_ack(self) -> None:
        assert decision(ack_enabled=False, autosend=None).ack_allowed is False

    def test_role_address_blocks_ack(self) -> None:
        assert decision(sender_addr="noreply@mail-demo.example", autosend=None).ack_allowed is False

    def test_missing_sender_blocks_ack(self) -> None:
        assert decision(sender_addr=None, autosend=None).ack_allowed is False


class TestRoleAddress:
    @pytest.mark.parametrize(
        "addr",
        [
            "noreply@mail-demo.example",
            "no-reply@mail-demo.example",
            "donotreply@mail-demo.example",
            "do-not-reply@mail-demo.example",
            "newsletter@mail-demo.example",
            "marketing@mail-demo.example",
            "notificaciones@mail-demo.example",
            "mailer-daemon@mail-demo.example",
            "postmaster@mail-demo.example",
        ],
    )
    def test_role_addresses(self, addr: str) -> None:
        assert is_role_address(addr) is True

    @pytest.mark.parametrize(
        "addr",
        ["ana.torres@paciente.example", "doctor@ceibo-dental.example", ""],
    )
    def test_human_addresses(self, addr: str) -> None:
        assert is_role_address(addr) is False

    def test_none_is_not_a_human_address(self) -> None:
        assert is_role_address(None) is True
