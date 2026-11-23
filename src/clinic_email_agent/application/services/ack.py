"""Auto-acknowledgement with the ticket number (S36, D31).

Every queued or handed-off request gets exactly one RFC 3834-compliant
acknowledgement, subject to the D31 skip rules and the persisted rate limits.
The ack is a fixed Spanish template, so it is safe even for injection-flagged
mail and it never satisfies the SLA.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict

from clinic_email_agent.application.ports.audit import AuditPort
from clinic_email_agent.application.ports.events import EventBusPort
from clinic_email_agent.application.ports.mail import (
    OutgoingMessage,
    SenderHealth,
    SenderPort,
    SendReceipt,
)
from clinic_email_agent.application.prompts.es import format_template
from clinic_email_agent.application.services.events import null_event_bus
from clinic_email_agent.application.services.ratelimit import RateLimiter
from clinic_email_agent.domain.clock import Clock, SystemClock
from clinic_email_agent.domain.enums import MailCategory
from clinic_email_agent.domain.models import ParsedEmail

_ROLE_LOCAL_PARTS = frozenset(
    {
        "mailer-daemon",
        "postmaster",
        "newsletter",
        "news",
        "marketing",
        "noreply",
        "no-reply",
        "donotreply",
        "do-not-reply",
        "notificaciones",
    }
)
_REPLY_PREFIX_RE = re.compile(r"^\s*(?:(?:re|rv|fw|fwd|reenviado|enc)\s*:\s*)+", re.IGNORECASE)
_TICKET_TAG_RE = re.compile(r"\s*\[CEI-\d{4}-\d{6}\]\s*$")


class AckContext(BaseModel):
    """Inputs of one acknowledgement decision."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    parsed: ParsedEmail
    ticket_number: str
    ticket_id: str
    category: MailCategory = MailCategory.REQUEST
    kind: Literal["ack", "emergency_ack"] = "ack"
    auth_failed: bool = False


class AckOutcome(BaseModel):
    """Whether the ack was sent, and why it was skipped when it was not."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    sent: bool
    skipped_reason: str | None = None
    message_id: str | None = None


def reply_subject(original: str, ticket: str) -> str:
    """Build ``Re: <clean subject> [ticket]`` without duplicated prefixes or tags."""
    base = _REPLY_PREFIX_RE.sub("", original).strip()
    base = _TICKET_TAG_RE.sub("", base).strip()
    return f"Re: {base} [{ticket}]" if base else f"Re: su solicitud [{ticket}]"


class AckService:
    """Build, filter (through the wrapped sender) and rate-limit acknowledgements."""

    def __init__(  # noqa: PLR0913 - explicit dependencies keep the ack auditable
        self,
        sender: SenderPort,
        rate_limiter: RateLimiter,
        audit: AuditPort,
        events: EventBusPort | None = None,
        *,
        clock: Clock | None = None,
        enabled: bool = True,
        from_addr: str = "citas@ceibo-dental.example",
        from_name: str = "Recepción — Clínica Dental Ceibo",
    ) -> None:
        self._sender = sender
        self._rate_limiter = rate_limiter
        self._audit = audit
        self._events = events or null_event_bus()
        self._clock = clock or SystemClock()
        self._enabled = enabled
        self._from_addr = from_addr
        self._from_name = from_name

    def maybe_send(self, ctx: AckContext) -> AckOutcome:
        """Send the ack when every D31 condition holds, otherwise record the skip."""
        reason = self._skip_reason(ctx)
        if reason is not None:
            self._audit_skip(ctx, reason)
            return AckOutcome(sent=False, skipped_reason=reason)
        recipient = ctx.parsed.from_.addr
        message = OutgoingMessage(
            from_addr=self._from_addr,
            from_name=self._from_name,
            to=[recipient],
            subject=reply_subject(ctx.parsed.subject, ctx.ticket_number),
            body_text=format_template(ctx.kind, ticket=ctx.ticket_number),
            in_reply_to=ctx.parsed.message_id,
            references=list(ctx.parsed.references),
            headers={
                "Auto-Submitted": "auto-replied",
                "X-Auto-Response-Suppress": "All",
                "Precedence": "bulk",
            },
            kind=ctx.kind,
            ticket=ctx.ticket_number,
        )
        receipt: SendReceipt = self._sender.send(message)
        self._rate_limiter.record(
            self._rate_limiter.hash_recipient(recipient),
            "ack",
            ticket_id=ctx.ticket_id,
        )
        self._audit_event(
            ctx,
            "mail.ack_sent",
            {
                "ticket": ctx.ticket_number,
                "kind": ctx.kind,
                "message_id": receipt.message_id,
            },
        )
        self._events.publish("mail.ack_sent", {"ticket": ctx.ticket_number, "kind": ctx.kind})
        return AckOutcome(sent=True, message_id=receipt.message_id)

    def health(self) -> SenderHealth:
        """Expose the wrapped sender health."""
        return self._sender.health()

    # ------------------------------------------------------------------ decisions
    def _skip_reason(self, ctx: AckContext) -> str | None:  # noqa: PLR0911 - one reason per rule
        if not self._enabled:
            return "disabled"
        if ctx.category is not MailCategory.REQUEST:
            return "category"
        local_part = ctx.parsed.from_.addr.split("@", 1)[0].strip().lower()
        if local_part in _ROLE_LOCAL_PARTS:
            return "role_address"
        if ctx.auth_failed:
            return "auth_failed"
        if self._already_acked(ctx.ticket_id):
            return "already_acked"
        verdict = self._rate_limiter.check(
            self._rate_limiter.hash_recipient(ctx.parsed.from_.addr), "ack"
        )
        if not verdict.allowed:
            return "rate_limited"
        return None

    def _already_acked(self, ticket_id: str) -> bool:
        repo = self._rate_limiter.repo
        lookup = getattr(repo, "has_for_ticket", None)
        if lookup is None:
            return False
        return bool(lookup(ticket_id, "ack"))

    def _audit_skip(self, ctx: AckContext, reason: str) -> None:
        self._audit_event(ctx, "mail.ack_skipped", {"ticket": ctx.ticket_number, "reason": reason})
        self._events.publish("mail.ack_skipped", {"ticket": ctx.ticket_number, "reason": reason})

    def _audit_event(self, ctx: AckContext, event: str, payload: dict[str, object]) -> None:
        self._audit.append(
            "ack_service",
            event,
            "ticket",
            ctx.ticket_id,
            dict(payload),
            ts=self._clock.now(),
        )


__all__ = ["AckContext", "AckOutcome", "AckService", "reply_subject"]
