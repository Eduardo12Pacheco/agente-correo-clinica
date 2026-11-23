"""Draft queue and operator revisions (S35, D33).

A draft is the email channel's approval card: created by ``queue_draft`` with
revision 0 written by the agent, edited by the operator (one revision per save,
word-level diff stored and audited) and approved or rejected through
``PipelineRunner.resume``. Approval executes proposed actions and sends the
message inside the graph, never in this service.
"""

from __future__ import annotations

import difflib
import re
import uuid
from collections.abc import Callable, Iterable
from typing import Any

from pydantic import BaseModel, ConfigDict

from clinic_email_agent.application.ports.audit import AuditPort
from clinic_email_agent.application.ports.events import EventBusPort
from clinic_email_agent.application.ports.repositories import (
    CitationRecord,
    DraftRecord,
    DraftRepo,
    DraftRevisionRecord,
    ProposedActionRecord,
)
from clinic_email_agent.application.services.events import null_event_bus
from clinic_email_agent.domain.clock import Clock, SystemClock
from clinic_email_agent.domain.enums import DraftStatus, RiskFlag
from clinic_email_agent.domain.errors import DomainError

_WORD_RE = re.compile(r"\S+\s*")
MIN_REJECT_REASON = 5

DryRun = Callable[[str], list[str]]
"""Return output-filter warning codes for a proposed body (UI dry-run)."""


class DraftNotFound(DomainError):
    """The draft id does not exist."""


class DraftConflict(DomainError):
    """The draft is no longer pending, so the operation is refused."""


class DraftValidationError(DomainError):
    """The operator input violates a rule (empty reason, blocked output...)."""


class RevisionResult(BaseModel):
    """Result of saving one operator revision."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    revision: int
    diff: dict[str, Any]
    stats: dict[str, int]
    warnings: list[str] = []


def compute_word_diff(previous: str, current: str) -> dict[str, Any]:
    """Return word-level segments plus insertion/deletion stats."""
    before = _WORD_RE.findall(previous)
    after = _WORD_RE.findall(current)
    segments: list[dict[str, str]] = []
    added = removed = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, before, after).get_opcodes():
        if tag == "equal":
            segments.append({"op": "equal", "text": "".join(before[i1:i2])})
            continue
        if tag in {"replace", "delete"} and i1 != i2:
            removed += i2 - i1
            segments.append({"op": "delete", "text": "".join(before[i1:i2])})
        if tag in {"replace", "insert"} and j1 != j2:
            added += j2 - j1
            segments.append({"op": "insert", "text": "".join(after[j1:j2])})
    return {"segments": segments, "stats": {"added": added, "removed": removed}}


class DraftService:
    """Create pending drafts, record operator edits and delegate decisions."""

    def __init__(
        self,
        *,
        drafts: DraftRepo,
        audit: AuditPort,
        events: EventBusPort | None = None,
        clock: Clock | None = None,
        dry_run: DryRun | None = None,
    ) -> None:
        self._drafts = drafts
        self._audit = audit
        self._events = events or null_event_bus()
        self._clock = clock or SystemClock()
        self._dry_run = dry_run
        self._runner: Any | None = None

    def attach_runner(self, runner: Any) -> None:
        """Late-bind the pipeline runner (it needs the compiled graph)."""
        self._runner = runner

    # ------------------------------------------------------------------ creation
    def create_pending(  # noqa: PLR0913 - the draft row mirrors the graph state
        self,
        *,
        thread_id: str,
        message_id: str,
        subject: str,
        body_text: str,
        ticket_id: str | None = None,
        citations: Iterable[CitationRecord] = (),
        proposed_actions: Iterable[ProposedActionRecord] = (),
        policy: dict[str, Any] | None = None,
        flags: Iterable[RiskFlag] = (),
        confidence: float = 0.0,
        graph_thread_id: str | None = None,
    ) -> DraftRecord:
        """Create a pending draft, its agent revision and supersede older ones."""
        now = self._clock.now()
        draft = DraftRecord(
            id=str(uuid.uuid4()),
            thread_id=thread_id,
            ticket_id=ticket_id,
            message_id=message_id,
            status=DraftStatus.PENDING,
            subject=subject,
            body_text=body_text,
            citations=list(citations),
            proposed_actions=list(proposed_actions),
            policy=dict(policy or {}),
            flags=list(flags),
            confidence=confidence,
            created_at=now,
            graph_thread_id=graph_thread_id,
        )
        superseded = self._drafts.supersede_older(thread_id, draft.id)
        self._drafts.create(draft)
        self._drafts.add_revision(
            DraftRevisionRecord(
                id=str(uuid.uuid4()),
                draft_id=draft.id,
                rev=0,
                author_kind="agent",
                body_text=body_text,
                subject=subject,
                created_at=now,
            )
        )
        self._audit.append(
            "draft_service",
            "draft.created",
            "draft",
            draft.id,
            {
                "thread_id": thread_id,
                "ticket_id": ticket_id or "",
                "flags": [flag.value for flag in draft.flags],
                "superseded": superseded,
            },
            ts=now,
        )
        self._events.publish(
            "draft.created",
            {
                "draft_id": draft.id,
                "thread_id": thread_id,
                "message_id": message_id,
                "ticket_id": ticket_id or "",
                "flags": [f.value for f in draft.flags],
            },
        )
        return draft

    # ------------------------------------------------------------------ edits
    def save_revision(
        self,
        draft_id: str,
        *,
        user: str,
        body_text: str,
        subject: str | None = None,
    ) -> RevisionResult:
        """Store one operator revision with a word-level diff and audit it."""
        draft = self._pending(draft_id)
        final_subject = draft.subject if subject is None else subject
        diff = compute_word_diff(draft.body_text, body_text)
        revision = self._drafts.next_revision(draft_id)
        now = self._clock.now()
        self._drafts.add_revision(
            DraftRevisionRecord(
                id=str(uuid.uuid4()),
                draft_id=draft_id,
                rev=revision,
                author_kind="operator",
                user_id=user,
                body_text=body_text,
                subject=final_subject,
                diff=diff,
                diff_stats=dict(diff["stats"]),
                created_at=now,
            )
        )
        self._drafts.set_content(draft_id, subject=final_subject, body_text=body_text)
        warnings = self._dry_run(body_text) if self._dry_run is not None else []
        self._audit.append(
            "operator",
            "draft.edited",
            "draft",
            draft_id,
            {"revision": revision, **dict(diff["stats"])},
            ts=now,
        )
        self._events.publish("draft.updated", {"draft_id": draft_id, "revision": revision})
        return RevisionResult(
            revision=revision,
            diff=diff,
            stats=dict(diff["stats"]),
            warnings=warnings,
        )

    # ------------------------------------------------------------------ decisions
    def approve(
        self,
        draft_id: str,
        *,
        user: str,
        body_text: str | None = None,
        subject: str | None = None,
        acknowledged_flags: bool = False,
    ) -> DraftRecord:
        """Validate the draft and resume the graph with an approval."""
        draft = self._pending(draft_id)
        if draft.flags and not acknowledged_flags:
            raise DraftValidationError("draft has risk flags that must be acknowledged")
        if body_text is not None:
            self.save_revision(draft_id, user=user, body_text=body_text, subject=subject)
        revision = self._drafts.next_revision(draft_id) - 1
        self._resume(draft_id, {"action": "approve", "operator": user, "revision": revision})
        updated = self._drafts.get(draft_id)
        if updated is None:  # pragma: no cover - defensive
            raise DraftNotFound(draft_id)
        return updated

    def reject(
        self, draft_id: str, *, user: str, reason: str, handoff: bool = False
    ) -> DraftRecord:
        """Resume the graph with a rejection and a mandatory reason."""
        self._pending(draft_id)
        if len(reason.strip()) < MIN_REJECT_REASON:
            raise DraftValidationError("a rejection reason of at least 5 characters is required")
        self._resume(
            draft_id,
            {"action": "reject", "operator": user, "reason": reason.strip(), "handoff": handoff},
        )
        updated = self._drafts.get(draft_id)
        if updated is None:  # pragma: no cover - defensive
            raise DraftNotFound(draft_id)
        return updated

    # ------------------------------------------------------------------ helpers
    def _pending(self, draft_id: str) -> DraftRecord:
        draft = self._drafts.get(draft_id)
        if draft is None:
            raise DraftNotFound(draft_id)
        if draft.status is not DraftStatus.PENDING:
            raise DraftConflict(f"draft is {draft.status.value}, not pending")
        return draft

    def _resume(self, draft_id: str, payload: dict[str, Any]) -> None:
        if self._runner is None:
            raise DraftConflict("pipeline runner is not attached")
        self._runner.resume(draft_id, payload)


__all__ = [
    "DraftConflict",
    "DraftNotFound",
    "DraftService",
    "DraftValidationError",
    "RevisionResult",
    "compute_word_diff",
]
