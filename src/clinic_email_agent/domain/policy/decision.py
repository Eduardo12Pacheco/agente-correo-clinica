"""Policy decision rules R01-R14 (D27, S32, S34, S35).

First match wins. The function is pure and receives every condition already
resolved (auto-send verdict, flags, identity, draft classes), so precedence is
testable without a database or a model.
"""

from __future__ import annotations

from dataclasses import dataclass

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
from clinic_email_agent.domain.models import PolicyDecision
from clinic_email_agent.domain.policy.autosend import AutoSendVerdict

ROLE_LOCAL_PARTS: frozenset[str] = frozenset(
    {
        "newsletter",
        "news",
        "marketing",
        "noreply",
        "no-reply",
        "donotreply",
        "do-not-reply",
        "notificaciones",
        "mailer-daemon",
        "postmaster",
    }
)

QUEUE_FORCING_FLAGS: frozenset[RiskFlag] = frozenset(
    {
        RiskFlag.INJECTION_VISIBLE,
        RiskFlag.INJECTION_HIDDEN,
        RiskFlag.SENDER_MISMATCH_OTHER_PATIENT,
        RiskFlag.IDENTITY_FAILED,
        RiskFlag.PHISHING_SUSPECT,
        RiskFlag.DANGEROUS_ATTACHMENT,
        RiskFlag.OUTPUT_BLOCKED,
        RiskFlag.UNGROUNDED_FACT,
        RiskFlag.RELEASED_FROM_QUARANTINE,
    }
)

_ACKLESS_OUTCOMES = frozenset(
    {
        Outcome.SUPPRESS,
        Outcome.QUARANTINE,
        Outcome.HUMAN_OWNED,
        Outcome.AUTO_SEND,
    }
)


def is_role_address(addr: str | None) -> bool:
    """Return whether ``addr`` is an automated or role mailbox (D22)."""
    if addr is None:
        return True
    local = addr.split("@", 1)[0].strip().lower()
    return local in ROLE_LOCAL_PARTS


@dataclass(frozen=True)
class DecisionContext:
    """Every input needed to apply R01-R14 in order."""

    sender_is_clinic: bool = False
    category: MailCategory = MailCategory.REQUEST
    thread_status: ThreadStatus = ThreadStatus.BOT
    flags: tuple[RiskFlag, ...] = ()
    intent: Intent = Intent.OTRO
    identity_status: IdentityStatus = IdentityStatus.NOT_REQUESTED
    proposed_actions: int = 0
    draft_classes: tuple[DataClass, ...] = ()
    language: Language = Language.ES
    autosend: AutoSendVerdict | None = None
    sender_addr: str | None = None
    auth_failed: bool = False
    ack_enabled: bool = True


def _ack_allowed(ctx: DecisionContext, outcome: Outcome) -> bool:
    if outcome in _ACKLESS_OUTCOMES:
        return False
    if not ctx.ack_enabled or ctx.category is not MailCategory.REQUEST:
        return False
    return not (ctx.auth_failed or is_role_address(ctx.sender_addr))


def _decision(  # noqa: PLR0913 - one keyword per decision field
    ctx: DecisionContext,
    *,
    rule_id: str,
    outcome: Outcome,
    reasons: list[str],
    risk_level: RiskLevel,
    ticket_kind: TicketKind | None = None,
    priority: Priority = Priority.NORMAL,
) -> PolicyDecision:
    return PolicyDecision(
        outcome=outcome,
        reasons=reasons,
        rule_id=rule_id,
        risk_level=risk_level,
        ack_allowed=_ack_allowed(ctx, outcome),
        ticket_kind=ticket_kind,
        priority=priority,
    )


def decide(ctx: DecisionContext) -> PolicyDecision:  # noqa: PLR0911, PLR0912
    """Apply R01-R14 (first match wins) and return the policy decision."""
    if ctx.sender_is_clinic:
        return _decision(
            ctx,
            rule_id="R01",
            outcome=Outcome.SUPPRESS,
            reasons=["sender_is_clinic"],
            risk_level=RiskLevel.LOW,
        )

    if ctx.category in (MailCategory.BOUNCE, MailCategory.AUTO_REPLY, MailCategory.NEWSLETTER):
        return _decision(
            ctx,
            rule_id="R02",
            outcome=Outcome.SUPPRESS,
            reasons=[f"category={ctx.category.value}"],
            risk_level=RiskLevel.LOW,
        )

    if ctx.category in (MailCategory.SPAM, MailCategory.PHISHING):
        return _decision(
            ctx,
            rule_id="R03",
            outcome=Outcome.QUARANTINE,
            reasons=[f"category={ctx.category.value}"],
            risk_level=RiskLevel.HIGH,
        )

    if ctx.thread_status is ThreadStatus.HUMAN:
        return _decision(
            ctx,
            rule_id="R04",
            outcome=Outcome.HUMAN_OWNED,
            reasons=["thread_status=human"],
            risk_level=RiskLevel.LOW,
        )

    if ctx.intent is Intent.EMERGENCIA or RiskFlag.EMERGENCY in ctx.flags:
        return _decision(
            ctx,
            rule_id="R05",
            outcome=Outcome.HANDOFF,
            reasons=["emergency"],
            risk_level=RiskLevel.HIGH,
            ticket_kind=TicketKind.EMERGENCY,
            priority=Priority.URGENT,
        )

    if ctx.identity_status is IdentityStatus.LOCKED:
        return _decision(
            ctx,
            rule_id="R06",
            outcome=Outcome.HANDOFF,
            reasons=["identity=locked"],
            risk_level=RiskLevel.HIGH,
        )

    if ctx.intent is Intent.PRIVACIDAD_LOPDP or RiskFlag.P3_REQUEST in ctx.flags:
        return _decision(
            ctx,
            rule_id="R07",
            outcome=Outcome.HANDOFF,
            reasons=["privacy_request"],
            risk_level=RiskLevel.MEDIUM,
            ticket_kind=TicketKind.PRIVACY,
        )

    queue_flags = [flag for flag in ctx.flags if flag in QUEUE_FORCING_FLAGS]
    if queue_flags:
        return _decision(
            ctx,
            rule_id="R08",
            outcome=Outcome.QUEUE,
            reasons=[f"flag={flag.value}" for flag in queue_flags],
            risk_level=RiskLevel.HIGH,
        )

    if ctx.intent is Intent.QUEJA:
        return _decision(
            ctx,
            rule_id="R09",
            outcome=Outcome.QUEUE,
            reasons=["intent=queja"],
            risk_level=RiskLevel.HIGH,
            ticket_kind=TicketKind.COMPLAINT,
            priority=Priority.HIGH,
        )

    if ctx.proposed_actions:
        return _decision(
            ctx,
            rule_id="R10",
            outcome=Outcome.QUEUE,
            reasons=[f"proposed_actions={ctx.proposed_actions}"],
            risk_level=RiskLevel.MEDIUM,
        )

    personal_classes = [level for level in ctx.draft_classes if level > DataClass.P0]
    if personal_classes:
        return _decision(
            ctx,
            rule_id="R11",
            outcome=Outcome.QUEUE,
            reasons=[f"draft_class={level.code}" for level in personal_classes],
            risk_level=RiskLevel.MEDIUM,
        )

    if ctx.language is not Language.ES:
        return _decision(
            ctx,
            rule_id="R12",
            outcome=Outcome.QUEUE,
            reasons=[f"language={ctx.language.value}"],
            risk_level=RiskLevel.MEDIUM,
        )

    if ctx.autosend is not None and ctx.autosend.passed and not ctx.flags:
        return _decision(
            ctx,
            rule_id="R13",
            outcome=Outcome.AUTO_SEND,
            reasons=["autosend_passed"],
            risk_level=RiskLevel.LOW,
        )

    reasons = ["no_autosend_pass"]
    if ctx.flags:
        reasons.append("risk_flags")
    if ctx.autosend is not None:
        reasons.extend(f"autosend_failed={code}" for code in ctx.autosend.failed)
    return _decision(
        ctx,
        rule_id="R14",
        outcome=Outcome.QUEUE,
        reasons=reasons,
        risk_level=RiskLevel.MEDIUM,
    )
