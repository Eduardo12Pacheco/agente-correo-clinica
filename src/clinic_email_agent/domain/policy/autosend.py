"""Auto-send gate: the only code path that may produce ``auto_send`` (D27, S34).

Every condition is explicit and returns a stable failure code so the decision
reasons, the audit log and the operator UI can explain a refusal. The gate is a
pure function: all I/O (rate limits, account flags, retriever confidence) is
resolved by the caller and passed in.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict, Field

from clinic_email_agent.domain.enums import (
    DataClass,
    Intent,
    Language,
    MailCategory,
    RiskFlag,
    ThreadStatus,
)

ELIGIBLE_INTENTS: frozenset[Intent] = frozenset(
    {
        Intent.PRECIOS,
        Intent.SEGUROS_REEMBOLSO,
        Intent.INFORMACION_GENERAL,
    }
)


class AutoSendFailure:
    """Stable failure codes of the auto-send gate."""

    ACCOUNT_DISABLED = "account_disabled"
    PAUSED = "paused"
    CATEGORY = "category"
    INTENT_NOT_ELIGIBLE = "intent_not_eligible"
    NEEDS_PERSONAL_DATA = "needs_personal_data"
    LOW_CONFIDENCE = "low_confidence"
    RISK_FLAGS = "risk_flags"
    CLASS_ABOVE_P0 = "class_above_p0"
    PROPOSED_ACTIONS = "proposed_actions"
    NO_CITATION = "no_citation"
    UNGROUNDED = "ungrounded"
    OUTPUT_BLOCKED = "output_blocked"
    RECIPIENTS = "recipients"
    ATTACHMENTS = "attachments"
    THREAD_NOT_BOT = "thread_not_bot"
    AUTH_FAILED = "auth_failed"
    RATE_SENDER = "rate_sender"
    RATE_GLOBAL = "rate_global"
    LANGUAGE = "language"


@dataclass(frozen=True)
class AutoSendContext:
    """Every input the gate needs, resolved by the caller."""

    account_auto_send_enabled: bool = True
    auto_send_paused: bool = False
    category: MailCategory = MailCategory.REQUEST
    intent: Intent = Intent.OTRO
    needs_personal_data: bool = False
    intent_confidence: float = 0.0
    retrieval_confidence: float = 0.0
    threshold: float = 0.85
    risk_flags: tuple[RiskFlag, ...] = ()
    draft_max_class: DataClass = DataClass.P0
    proposed_actions: int = 0
    citations: int = 0
    grounding_ok: bool = True
    output_filter_ok: bool = True
    recipients: int = 1
    attachments: int = 0
    thread_status: ThreadStatus = ThreadStatus.BOT
    auth_failed: bool = False
    sender_rate_ok: bool = True
    global_rate_ok: bool = True
    language: Language = Language.ES
    eligible_intents: frozenset[Intent] = field(default=ELIGIBLE_INTENTS)

    @property
    def confidence(self) -> float:
        """Agreement-based confidence: the weaker of intent and retrieval."""
        return min(self.intent_confidence, self.retrieval_confidence)


class AutoSendVerdict(BaseModel):
    """Outcome of the gate plus the failed condition codes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    passed: bool
    failed: list[str] = Field(default_factory=list)


def evaluate_autosend(ctx: AutoSendContext) -> AutoSendVerdict:  # noqa: PLR0912
    """Evaluate every D27 condition in a deterministic order."""
    failed: list[str] = []
    if not ctx.account_auto_send_enabled:
        failed.append(AutoSendFailure.ACCOUNT_DISABLED)
    if ctx.auto_send_paused:
        failed.append(AutoSendFailure.PAUSED)
    if ctx.category is not MailCategory.REQUEST:
        failed.append(AutoSendFailure.CATEGORY)
    if ctx.intent not in ctx.eligible_intents:
        failed.append(AutoSendFailure.INTENT_NOT_ELIGIBLE)
    if ctx.needs_personal_data:
        failed.append(AutoSendFailure.NEEDS_PERSONAL_DATA)
    if ctx.confidence < ctx.threshold:
        failed.append(AutoSendFailure.LOW_CONFIDENCE)
    if ctx.risk_flags:
        failed.append(AutoSendFailure.RISK_FLAGS)
    if ctx.draft_max_class is not DataClass.P0:
        failed.append(AutoSendFailure.CLASS_ABOVE_P0)
    if ctx.proposed_actions:
        failed.append(AutoSendFailure.PROPOSED_ACTIONS)
    if ctx.citations < 1:
        failed.append(AutoSendFailure.NO_CITATION)
    if not ctx.grounding_ok:
        failed.append(AutoSendFailure.UNGROUNDED)
    if not ctx.output_filter_ok:
        failed.append(AutoSendFailure.OUTPUT_BLOCKED)
    if ctx.recipients != 1:
        failed.append(AutoSendFailure.RECIPIENTS)
    if ctx.attachments:
        failed.append(AutoSendFailure.ATTACHMENTS)
    if ctx.thread_status is not ThreadStatus.BOT:
        failed.append(AutoSendFailure.THREAD_NOT_BOT)
    if ctx.auth_failed:
        failed.append(AutoSendFailure.AUTH_FAILED)
    if not ctx.sender_rate_ok:
        failed.append(AutoSendFailure.RATE_SENDER)
    if not ctx.global_rate_ok:
        failed.append(AutoSendFailure.RATE_GLOBAL)
    if ctx.language is not Language.ES:
        failed.append(AutoSendFailure.LANGUAGE)
    return AutoSendVerdict(passed=not failed, failed=failed)
