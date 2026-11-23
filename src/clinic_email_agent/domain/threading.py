"""Deterministic email threading (D20, S15).

Resolution order: ``In-Reply-To``, then ``References`` (last to first), then a
``[CEI-...]`` ticket tag with a matching participant, then the normalised subject
with the same sender inside the 14-day window, else a new thread.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from clinic_email_agent.domain.enums import RiskFlag
from clinic_email_agent.domain.models import ParsedEmail
from clinic_email_agent.domain.tickets import parse_ticket

_SUBJECT_PREFIX_RE = re.compile(
    r"^\s*(?:(?:re|rv|fw|fwd|reenviado|reenv|enc)\s*:\s*)+", re.IGNORECASE
)
_TICKET_TAG_RE = re.compile(r"\[?\s*CEI-\d{4}-\d{6}\s*\]?", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")
_THREAD_WINDOW = timedelta(days=14)


class ThreadIndex(Protocol):
    """Read-only view the threading decision needs from persistence."""

    def by_message_id(self, message_id: str) -> ThreadRef | None: ...

    def by_ticket(self, ticket: str) -> ThreadRef | None: ...

    def recent_by_subject(
        self, norm_subject: str, sender: str, since: datetime
    ) -> ThreadRef | None: ...


@dataclass(frozen=True)
class ThreadRef:
    """Minimal thread data used by the decision (T7 implements the index)."""

    thread_id: str
    participants: frozenset[str] = frozenset()
    last_message_at: datetime | None = None


@dataclass(frozen=True)
class ThreadDecision:
    """Chosen thread plus the reason and any security flags."""

    thread_id: str | None
    reason: str
    flags: tuple[RiskFlag, ...] = ()


def normalise_subject(subject: str) -> str:
    """Strip reply/forward prefixes and ticket tags, collapse and lower-case."""
    value = _SUBJECT_PREFIX_RE.sub("", subject or "")
    value = _TICKET_TAG_RE.sub(" ", value)
    value = _WHITESPACE_RE.sub(" ", value).strip()
    return value.lower()


def _sender(parsed: ParsedEmail) -> str:
    return parsed.from_.addr.strip().lower()


def _participant_matches(ref: ThreadRef, sender: str) -> bool:
    return sender in {participant.strip().lower() for participant in ref.participants}


def decide_thread(
    parsed: ParsedEmail,
    index: ThreadIndex,
    *,
    now: datetime,
    window: timedelta = _THREAD_WINDOW,
) -> ThreadDecision:
    """Resolve the thread for ``parsed`` deterministically and idempotently."""
    if parsed.in_reply_to:
        reference = index.by_message_id(parsed.in_reply_to)
        if reference is not None:
            return ThreadDecision(thread_id=reference.thread_id, reason="in_reply_to")

    for message_id in reversed(parsed.references):
        reference = index.by_message_id(message_id)
        if reference is not None:
            return ThreadDecision(thread_id=reference.thread_id, reason="references")

    flags: list[RiskFlag] = []
    ticket = parse_ticket(parsed.subject)
    if ticket is not None:
        ticket_ref = index.by_ticket(ticket)
        if ticket_ref is not None:
            sender = _sender(parsed)
            referenced_threads = {
                reference.thread_id
                for message_id in (
                    ([parsed.in_reply_to] if parsed.in_reply_to else []) + parsed.references
                )
                if (reference := index.by_message_id(message_id)) is not None
            }
            if _participant_matches(ticket_ref, sender) or (
                ticket_ref.thread_id in referenced_threads
            ):
                return ThreadDecision(thread_id=ticket_ref.thread_id, reason="ticket_tag")
        flags.append(RiskFlag.TICKET_TAG_UNTRUSTED)

    subject = normalise_subject(parsed.subject)
    sender = _sender(parsed)
    if subject and sender:
        subject_ref = index.recent_by_subject(subject, sender, now - window)
        if subject_ref is not None:
            return ThreadDecision(
                thread_id=subject_ref.thread_id,
                reason="subject",
                flags=tuple(flags),
            )

    return ThreadDecision(thread_id=None, reason="new", flags=tuple(flags))
