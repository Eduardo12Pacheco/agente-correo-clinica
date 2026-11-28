"""Tracing service: one trace and timed spans per pipeline run (S45)."""

from __future__ import annotations

import hashlib
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta

from clinic_email_agent.application.ports.repositories import (
    TraceRecord,
    TraceRepo,
    TraceSpanRecord,
)
from clinic_email_agent.application.ports.tracing import SpanHandle
from clinic_email_agent.domain.clock import Clock

# Deterministic fake-model durations: realistic for a local pipeline and stable
# across runs so screenshots and CSVs do not depend on machine load.
_NODE_DURATIONS_MS: dict[str, int] = {
    "ingest": 9,
    "parse_mime": 16,
    "thread_message": 7,
    "triage": 34,
    "detect_injection": 11,
    "classify": 420,
    "extract_entities": 12,
    "verify_identity": 10,
    "agent_draft": 540,
    "compose_draft": 260,
    "decide_policy": 8,
    "send_auto": 6,
    "queue_draft": 13,
    "send_ack": 18,
    "await_approval": 4,
    "apply_decision": 22,
    "suppress": 5,
    "quarantine": 6,
    "human_owned": 4,
    "finalize": 4,
}
_DEFAULT_DURATION_MS = 12


class _SpanHandle:
    """Mutable span payload passed to the traced node."""

    def __init__(self) -> None:
        self.detail: dict[str, object] = {}
        self.status = "ok"


class TracingService:
    """Write traces and spans through a ``TraceRepo`` using an injected clock."""

    def __init__(
        self,
        repo: TraceRepo,
        clock: Clock,
        *,
        deterministic_durations: bool = False,
    ) -> None:
        self._repo = repo
        self._clock = clock
        self._deterministic = deterministic_durations
        self._lock = threading.Lock()
        self._trace_ids: dict[str, str] = {}
        self._sequences: dict[str, int] = {}
        self._durations: dict[str, int] = {}

    def start_run(
        self,
        run_id: str,
        *,
        message_id: str | None = None,
        ticket_id: str | None = None,
        model: str = "",
    ) -> str:
        trace_id = str(uuid.uuid4())
        self._repo.start(
            TraceRecord(
                id=trace_id,
                run_id=run_id,
                message_id=message_id,
                ticket_id=ticket_id,
                started_at=self._clock.now(),
                model=model,
            )
        )
        with self._lock:
            self._trace_ids[run_id] = trace_id
            self._sequences[trace_id] = 0
            self._durations[trace_id] = 0
        return trace_id

    def _synthetic_duration(self, run_id: str, node: str, seq: int) -> int:
        base = _NODE_DURATIONS_MS.get(node, _DEFAULT_DURATION_MS)
        digest = hashlib.sha256(f"{run_id}:{node}:{seq}".encode()).digest()
        jitter = int.from_bytes(digest[:2], "big") % (base // 2 + 1)
        return max(1, base + jitter)

    @contextmanager
    def span(self, run_id: str, node: str) -> Iterator[SpanHandle]:
        trace_id = self._trace_ids.get(run_id)
        if trace_id is None:
            trace = self._repo.by_run_id(run_id)
            if trace is None:
                raise KeyError(f"unknown run: {run_id}")
            with self._lock:
                self._trace_ids[run_id] = trace.id
                self._sequences[trace.id] = len(self._repo.spans(trace.id))
                self._durations[trace.id] = sum(
                    span.duration_ms for span in self._repo.spans(trace.id)
                )
            trace_id = trace.id
        handle = _SpanHandle()
        started = self._clock.now()
        try:
            yield handle
        except BaseException as exc:
            handle.status = "error"
            handle.detail.setdefault("error", str(exc))
            raise
        finally:
            with self._lock:
                seq = self._sequences[trace_id]
                self._sequences[trace_id] = seq + 1
            if self._deterministic:
                duration_ms = self._synthetic_duration(run_id, node, seq)
            else:
                finished = self._clock.now()
                duration_ms = max(0, int((finished - started).total_seconds() * 1000))
            with self._lock:
                self._durations[trace_id] = self._durations.get(trace_id, 0) + duration_ms
            self._repo.add_span(
                TraceSpanRecord(
                    id=str(uuid.uuid4()),
                    trace_id=trace_id,
                    seq=seq,
                    node=node,
                    started_at=started,
                    duration_ms=duration_ms,
                    status=handle.status,
                    detail=dict(handle.detail),
                )
            )

    def finish_run(  # noqa: PLR0913 - explicit tracing API
        self,
        run_id: str,
        *,
        status: str = "ok",
        outcome: str | None = None,
        tokens_in: int | None = None,
        tokens_out: int | None = None,
        message_id: str | None = None,
        ticket_id: str | None = None,
    ) -> None:
        trace = self._repo.by_run_id(run_id)
        if trace is None:
            raise KeyError(f"unknown run: {run_id}")
        finished_at = self._clock.now()
        if self._deterministic:
            total_ms = self._durations.get(trace.id, 0)
            if total_ms == 0:
                total_ms = sum(span.duration_ms for span in self._repo.spans(trace.id))
            finished_at = trace.started_at + timedelta(milliseconds=total_ms)
        self._repo.finish(
            trace.id,
            status=status,
            finished_at=finished_at,
            outcome=outcome,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            message_id=message_id,
            ticket_id=ticket_id,
        )

    def get(self, trace_id: str) -> TraceRecord | None:
        return self._repo.get(trace_id)

    def by_run_id(self, run_id: str) -> TraceRecord | None:
        return self._repo.by_run_id(run_id)

    def spans(self, trace_id: str) -> list[TraceSpanRecord]:
        return self._repo.spans(trace_id)


__all__ = ["TracingService"]
