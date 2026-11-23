"""Guarded sender: the deterministic output filter around every ``SenderPort`` (S32).

``GuardedSender`` is the only component that calls a real sender. It validates
header safety, adds the RFC 3834 headers to acknowledgements and runs the
``OutputFilter`` on both the subject and the body. A reply that violates the
policy raises ``PolicyViolation`` (the operator sees the violation and the
draft stays pending); auto-replies and acknowledgements are replaced by the safe
fallback so a blocked control message never leaks and never disappears.
"""

from __future__ import annotations

from collections.abc import Callable

from clinic_email_agent.application.ports.audit import AuditPort
from clinic_email_agent.application.ports.events import EventBusPort
from clinic_email_agent.application.ports.mail import (
    OutgoingMessage,
    SenderHealth,
    SenderPort,
    SendReceipt,
)
from clinic_email_agent.application.prompts.es import BLOCKED_FALLBACK
from clinic_email_agent.application.services.events import null_event_bus
from clinic_email_agent.domain.clock import Clock, SystemClock
from clinic_email_agent.domain.errors import HeaderInjection, PolicyViolation
from clinic_email_agent.domain.policy.classification import Clearance
from clinic_email_agent.domain.policy.output_filter import OutputFilter, Violation

FilterFactory = Callable[[OutgoingMessage], tuple[OutputFilter, Clearance]]
"""Return the filter and the clearance that apply to one outgoing message."""

_ACK_HEADERS = {
    "Auto-Submitted": "auto-replied",
    "X-Auto-Response-Suppress": "All",
    "Precedence": "bulk",
}
_CONTROL_KINDS = frozenset({"ack", "auto", "emergency_ack"})
_ACK_KINDS = frozenset({"ack", "emergency_ack"})
_FORBIDDEN_IN_HEADER = ("\r", "\n")


def _safe_subject(message: OutgoingMessage) -> str:
    return f"Re: {message.ticket}" if message.ticket else "Re: su solicitud"


def _violation_codes(violations: list[Violation]) -> list[str]:
    return sorted({violation.code for violation in violations})


class GuardedSender:
    """Wrap a sender with header validation, RFC 3834 headers and the output filter."""

    def __init__(  # noqa: PLR0913 - explicit dependencies keep the filter auditable
        self,
        inner: SenderPort,
        output_filter_factory: FilterFactory,
        audit: AuditPort,
        events: EventBusPort | None = None,
        *,
        clock: Clock | None = None,
        fallback_text: str = BLOCKED_FALLBACK,
    ) -> None:
        self._inner = inner
        self._factory = output_filter_factory
        self._audit = audit
        self._events = events or null_event_bus()
        self._clock = clock or SystemClock()
        self._fallback = fallback_text

    def send(self, message: OutgoingMessage) -> SendReceipt:
        """Filter ``message`` and delegate to the wrapped sender."""
        self._validate_headers(message)
        prepared = self._with_ack_headers(message)
        output_filter, clearance = self._factory(prepared)
        body = output_filter.check(prepared.body_text, clearance=clearance)
        subject = output_filter.check(prepared.subject, clearance=clearance)
        if body.allowed and subject.allowed:
            return self._inner.send(prepared)
        codes = _violation_codes([*body.violations, *subject.violations])
        self._audit_blocked(prepared, codes)
        if prepared.kind in _CONTROL_KINDS:
            filtered = prepared.model_copy(
                update={
                    "body_text": self._fallback,
                    "subject": _safe_subject(prepared) if not subject.allowed else prepared.subject,
                }
            )
            return self._inner.send(filtered)
        raise PolicyViolation("outgoing message blocked by the output filter", violations=codes)

    def health(self) -> SenderHealth:
        """Expose the wrapped sender health (never contains credentials)."""
        return self._inner.health()

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _validate_headers(message: OutgoingMessage) -> None:
        values: list[tuple[str, str]] = [
            ("from_addr", message.from_addr),
            ("subject", message.subject),
            ("in_reply_to", message.in_reply_to or ""),
            *((f"to[{index}]", value) for index, value in enumerate(message.to)),
            *((f"cc[{index}]", value) for index, value in enumerate(message.cc)),
            *((f"references[{index}]", value) for index, value in enumerate(message.references)),
        ]
        for name, value in message.headers.items():
            if any(marker in name for marker in _FORBIDDEN_IN_HEADER):
                raise HeaderInjection(f"header name contains CR/LF: {name!r}")
            values.append((name, value))
        for name, value in values:
            if any(marker in value for marker in _FORBIDDEN_IN_HEADER):
                raise HeaderInjection(f"header value contains CR/LF: {name}")

    @staticmethod
    def _with_ack_headers(message: OutgoingMessage) -> OutgoingMessage:
        if message.kind not in _ACK_KINDS:
            return message
        headers = {**message.headers, **_ACK_HEADERS}
        return message.model_copy(update={"headers": headers})

    def _audit_blocked(self, message: OutgoingMessage, codes: list[str]) -> None:
        now = self._clock.now()
        self._audit.append(
            "guarded_sender",
            "policy.blocked_output",
            "message",
            message.ticket or message.in_reply_to or "outgoing",
            {
                "kind": message.kind,
                "codes": codes,
                "recipients": len(message.to),
                "blocked_at": now.isoformat(),
            },
            ts=now,
        )
        self._events.publish(
            "policy.blocked_output",
            {"kind": message.kind, "codes": codes, "ticket": message.ticket},
        )


__all__ = ["FilterFactory", "GuardedSender"]
