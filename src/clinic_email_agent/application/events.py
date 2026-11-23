"""Typed public events emitted by one pipeline run (S66, T14).

``AgentEvent`` is a discriminated union of frozen models. The pipeline bus
publishes plain JSON payloads; :func:`agent_events` maps those payloads to the
public models so the SDK never leaks internal event names.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class _Event(BaseModel):
    """Common shape of every public event."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    at: datetime | None = None


class EmailReceived(_Event):
    """The mailbox stored a new inbound message."""

    type: Literal["email_received"] = "email_received"
    message_id: str
    account_id: str = ""
    raw_sha256: str = ""


class EmailParsed(_Event):
    """MIME parsing finished; only sanitised visible text reaches the LLM."""

    type: Literal["email_parsed"] = "email_parsed"
    message_id: str
    subject: str = ""
    attachments: int = 0
    hidden_segments: int = 0
    body_chars: int = 0


class SecurityAssessed(_Event):
    """Deterministic security assessment of the inbound message."""

    type: Literal["security_assessed"] = "security_assessed"
    message_id: str
    category: str = "request"
    phishing_score: float = 0.0
    spam_score: float = 0.0
    flags: list[str] = Field(default_factory=list)


class IntentClassified(_Event):
    """Agreement-based intent and language classification."""

    type: Literal["intent_classified"] = "intent_classified"
    message_id: str
    intent: str = "otro"
    language: str = "es"
    confidence: float = 0.0
    source: str = "rule"


class IdentityChecked(_Event):
    """Identity verification outcome for the current run."""

    type: Literal["identity_checked"] = "identity_checked"
    message_id: str
    status: str = "not_requested"


class ToolCalled(_Event):
    """One tool call that went through the policy gate."""

    type: Literal["tool_called"] = "tool_called"
    message_id: str = ""
    tool: str = ""
    status: str = "ok"
    max_class: str = "P0"


class DraftCreated(_Event):
    """A draft was queued for operator approval."""

    type: Literal["draft_created"] = "draft_created"
    draft_id: str
    message_id: str = ""
    ticket: str | None = None
    flags: list[str] = Field(default_factory=list)


class PolicyDecided(_Event):
    """The R01-R14 policy decision for the current message."""

    type: Literal["policy_decided"] = "policy_decided"
    message_id: str
    outcome: str = "queue"
    rule_id: str = ""
    reasons: list[str] = Field(default_factory=list)


class EmailSent(_Event):
    """An automatic reply or an approved draft left the clinic mailbox."""

    type: Literal["email_sent"] = "email_sent"
    message_id: str = ""
    draft_id: str | None = None
    sent_message_id: str = ""
    kind: str = "reply"


class DraftApproved(_Event):
    """An operator approved a draft."""

    type: Literal["draft_approved"] = "draft_approved"
    draft_id: str
    operator: str = ""


class DraftRejected(_Event):
    """An operator rejected a draft with a mandatory reason."""

    type: Literal["draft_rejected"] = "draft_rejected"
    draft_id: str
    operator: str = ""
    reason: str = ""


type AgentEvent = Annotated[
    EmailReceived
    | EmailParsed
    | SecurityAssessed
    | IntentClassified
    | IdentityChecked
    | ToolCalled
    | DraftCreated
    | PolicyDecided
    | EmailSent
    | DraftApproved
    | DraftRejected,
    Field(discriminator="type"),
]


def _float(payload: Mapping[str, Any], key: str) -> float:
    try:
        return float(payload.get(key, 0.0) or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _int(payload: Mapping[str, Any], key: str) -> int:
    try:
        return int(payload.get(key, 0) or 0)
    except (TypeError, ValueError):
        return 0


def _event(  # noqa: PLR0911 - one branch per public event type
    raw_type: str, payload: Mapping[str, Any], message_id: str
) -> AgentEvent | None:
    data = dict(payload)
    mid = str(data.get("message_id") or message_id or "")
    if raw_type == "mail.received":
        return EmailReceived(
            message_id=str(data.get("message_id", "")),
            account_id=str(data.get("account_id", "")),
            raw_sha256=str(data.get("raw_sha256", "")),
        )
    if raw_type == "mail.parsed":
        return EmailParsed(
            message_id=mid,
            subject=str(data.get("subject", "")),
            attachments=_int(data, "attachments"),
            hidden_segments=_int(data, "hidden_segments"),
            body_chars=_int(data, "body_chars"),
        )
    if raw_type == "security.flagged":
        return SecurityAssessed(
            message_id=mid,
            category=str(data.get("category", "request")),
            phishing_score=_float(data, "phishing_score"),
            spam_score=_float(data, "spam_score"),
            flags=[str(item) for item in data.get("flags", [])],
        )
    if raw_type == "intent.classified":
        return IntentClassified(
            message_id=mid,
            intent=str(data.get("intent", "otro")),
            language=str(data.get("language", "es")),
            confidence=_float(data, "confidence"),
            source=str(data.get("source", "rule")),
        )
    if raw_type == "identity.checked":
        return IdentityChecked(message_id=mid, status=str(data.get("status", "not_requested")))
    if raw_type == "tool.called":
        return ToolCalled(
            message_id=mid,
            tool=str(data.get("tool", "")),
            status=str(data.get("status", "ok")),
            max_class=str(data.get("max_class", "P0")),
        )
    if raw_type == "draft.created":
        return DraftCreated(
            draft_id=str(data.get("draft_id", "")),
            message_id=mid,
            ticket=_optional(data.get("ticket_id")),
            flags=[str(item) for item in data.get("flags", [])],
        )
    if raw_type == "policy.decided":
        return PolicyDecided(
            message_id=mid,
            outcome=str(data.get("outcome", "queue")),
            rule_id=str(data.get("rule_id", "")),
            reasons=[str(item) for item in data.get("reasons", [])],
        )
    if raw_type == "mail.auto_sent":
        return EmailSent(
            message_id=mid,
            sent_message_id=str(data.get("sent_message_id", "")),
            kind="auto",
        )
    if raw_type == "draft.sent":
        return EmailSent(
            draft_id=str(data.get("draft_id", "")),
            message_id=mid,
            sent_message_id=str(data.get("sent_message_id", "")),
            kind="reply",
        )
    if raw_type == "draft.approved":
        return DraftApproved(
            draft_id=str(data.get("draft_id", "")), operator=str(data.get("operator", ""))
        )
    if raw_type == "draft.rejected":
        return DraftRejected(
            draft_id=str(data.get("draft_id", "")),
            operator=str(data.get("operator", "")),
            reason=str(data.get("reason", "")),
        )
    return None


def _optional(value: object) -> str | None:
    return str(value) if value not in (None, "") else None


def agent_events(
    raws: Iterable[tuple[str, Mapping[str, Any]]], *, message_id: str = ""
) -> list[AgentEvent]:
    """Map internal event payloads to the public typed union."""
    events: list[AgentEvent] = []
    for raw_type, payload in raws:
        event = _event(raw_type, payload, message_id)
        if event is not None:
            events.append(event)
    return events


__all__ = [
    "AgentEvent",
    "DraftApproved",
    "DraftCreated",
    "DraftRejected",
    "EmailParsed",
    "EmailReceived",
    "EmailSent",
    "IdentityChecked",
    "IntentClassified",
    "PolicyDecided",
    "SecurityAssessed",
    "ToolCalled",
    "agent_events",
]
