"""Pipeline runner: idempotent entry, SQLite durability and approval resume (D7)."""

from __future__ import annotations

import hashlib
import threading
import uuid
from collections.abc import Mapping
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from langgraph.types import Command
from pydantic import BaseModel, ConfigDict, Field

from clinic_email_agent.application.graph.builder import build_graph
from clinic_email_agent.application.graph.deps import GraphDeps
from clinic_email_agent.application.ports.events import EventBusPort

_MAX_FAILED_ATTEMPTS = 3

_RECORDED: ContextVar[list[tuple[str, dict[str, Any]]] | None] = ContextVar(
    "pipeline_events", default=None
)


class RecordingEventBus:
    """Forward to the real bus and record the events of the current run."""

    def __init__(self, forward: EventBusPort) -> None:
        self._forward = forward

    def publish(self, type: str, data: Mapping[str, Any]) -> None:
        recorded = _RECORDED.get()
        if recorded is not None:
            recorded.append((type, dict(data)))
        self._forward.publish(type, data)

    def begin(self) -> list[tuple[str, dict[str, Any]]]:
        events: list[tuple[str, dict[str, Any]]] = []
        _RECORDED.set(events)
        return events

    @staticmethod
    def end() -> None:
        _RECORDED.set(None)


class RunResult(BaseModel):
    """Outcome of one pipeline invocation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str
    message_id: str = ""
    outcome: str = ""
    ticket: str | None = None
    draft_id: str | None = None
    interrupted: bool = False
    subject: str = ""
    from_addr: str = ""
    to: list[str] = Field(default_factory=list)
    cc: list[str] = Field(default_factory=list)
    category: str = ""
    intent: str = ""
    language: str = ""
    confidence: float = 0.0
    identity_status: str = ""
    identity_patient_id: str | None = None
    flags: list[str] = Field(default_factory=list)
    sla_due_at: str | None = None
    events: list[tuple[str, dict[str, Any]]] = Field(default_factory=list)


def _addresses(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [
        str(item.get("addr", "")) for item in value if isinstance(item, dict) and item.get("addr")
    ]


@dataclass
class PipelineRunner:
    """Drive the compiled graph with per-thread locks and failure accounting."""

    deps: GraphDeps
    graph: Any = None
    saver: Any | None = None
    _locks: dict[str, threading.Lock] = field(default_factory=dict)
    _lock_registry: threading.Lock = field(default_factory=threading.Lock)
    _recorder: RecordingEventBus | None = None

    def __post_init__(self) -> None:
        if self.graph is None:
            self.graph = build_graph(self.deps, saver=self.saver)
        self._recorder = RecordingEventBus(self.deps.events)
        self.deps.events = self._recorder
        self.deps.draft_service.attach_runner(self)

    # ------------------------------------------------------------------ entry
    def run(
        self,
        raw: bytes,
        *,
        account_id: str,
        received_at: datetime,
        settings_override: dict[str, Any] | None = None,
        run_id: str | None = None,
    ) -> RunResult:
        """Process one raw message from the start of the graph."""
        identifier = run_id or str(uuid.uuid4())
        digest = hashlib.sha256(raw).hexdigest()
        self.deps.raw_store.put(raw)
        self.deps.tracer.start_run(identifier, model=getattr(self.deps.llm, "model", ""))
        settings = self.deps.settings.state()
        if settings_override:
            settings.update(settings_override)
        initial: dict[str, Any] = {
            "run_id": identifier,
            "message_id": "",
            "account_id": account_id,
            "received_at": received_at.isoformat(),
            "settings": settings,
            "raw_sha256": digest,
            "nonce": uuid.uuid4().hex[:16],
            "risk_flags": [],
            "steps": [],
            "errors": [],
        }
        cfg = {"configurable": {"thread_id": f"msg-{identifier}"}}
        return self._invoke(initial, cfg, run_id=identifier)

    def resume(self, draft_id: str, payload: dict[str, Any]) -> RunResult:
        """Resume an interrupted draft approval from its persisted checkpoint."""
        draft = self.deps.drafts.get(draft_id)
        if draft is None:
            raise KeyError(draft_id)
        thread_id = draft.graph_thread_id or f"msg-{draft.message_id}"
        cfg = {"configurable": {"thread_id": thread_id}}
        run_id = thread_id.removeprefix("msg-")
        if self.deps.tracer.by_run_id(run_id) is None:
            self.deps.tracer.start_run(run_id, model=getattr(self.deps.llm, "model", ""))
        recorded = self._recorder.begin() if self._recorder else []
        try:
            output = self.graph.invoke(Command(resume=payload), cfg, durability="sync")
        finally:
            if self._recorder:
                self._recorder.end()
        result = self._result(run_id=run_id, output=output, events=recorded)
        if not result.interrupted and result.outcome in {"", "duplicate"}:
            self.deps.tracer.finish_run(run_id, status="ok", outcome=result.outcome or "resumed")
        return result

    def pending_interrupts(self) -> list[dict[str, Any]]:
        """Return the drafts whose graph is waiting for approval."""
        from clinic_email_agent.domain.enums import DraftStatus  # noqa: PLC0415

        pending: list[dict[str, Any]] = []
        for draft in self.deps.drafts.list(status=DraftStatus.PENDING):
            if draft.graph_thread_id is None:
                continue
            snapshot = self.graph.get_state({"configurable": {"thread_id": draft.graph_thread_id}})
            tasks = getattr(snapshot, "tasks", ())
            if any(getattr(task, "interrupts", ()) for task in tasks):
                pending.append({"draft_id": draft.id, "thread_id": draft.graph_thread_id})
        return pending

    def _invoke(self, initial: dict[str, Any], cfg: dict[str, Any], *, run_id: str) -> RunResult:
        lock = self._lock_for(cfg["configurable"]["thread_id"])
        recorded = self._recorder.begin() if self._recorder else []
        with lock:
            try:
                output = self.graph.invoke(initial, cfg, durability="sync")
            except Exception as exc:
                self._failed(
                    run_id,
                    exc,
                    digest=initial["raw_sha256"],
                    account_id=str(initial.get("account_id", "")),
                )
                return RunResult(
                    run_id=run_id,
                    outcome="failed",
                    events=recorded,
                )
            finally:
                if self._recorder:
                    self._recorder.end()
        result = self._result(run_id=run_id, output=output, events=recorded)
        if not result.interrupted and result.outcome == "":
            self.deps.tracer.finish_run(run_id, status="ok", outcome="processed")
        return result

    def _result(
        self, *, run_id: str, output: Mapping[str, Any], events: list[tuple[str, dict[str, Any]]]
    ) -> RunResult:
        interrupts = output.get("__interrupt__") or ()
        interrupted = bool(interrupts)
        outcome = str((output.get("outcome") or {}).get("status", ""))
        parsed = output.get("parsed") or {}
        security = output.get("security") or {}
        intent = output.get("intent") or {}
        identity = output.get("identity") or {}
        ticket = output.get("ticket") or {}
        sender = parsed.get("from_") or {}
        return RunResult(
            run_id=run_id,
            message_id=str(output.get("message_id", "")),
            outcome=outcome,
            ticket=ticket.get("number"),
            draft_id=output.get("draft_id"),
            interrupted=interrupted,
            subject=str(parsed.get("subject", "")),
            from_addr=str(sender.get("addr", "")) if isinstance(sender, dict) else "",
            to=_addresses(parsed.get("to")),
            cc=_addresses(parsed.get("cc")),
            category=str(security.get("category", "")),
            intent=str(intent.get("label", "")),
            language=str(output.get("language", "")),
            confidence=float(intent.get("confidence", 0.0) or 0.0),
            identity_status=str(identity.get("status", "")),
            identity_patient_id=(
                str(identity.get("patient_id")) if identity.get("patient_id") else None
            ),
            flags=[str(item) for item in output.get("risk_flags", []) or []],
            sla_due_at=ticket.get("sla_due_at"),
            events=events,
        )

    def _failed(
        self, run_id: str, exc: Exception, *, digest: str = "", account_id: str = ""
    ) -> None:
        deps = self.deps
        deps.tracer.finish_run(run_id, status="failed", outcome="failed")
        message = deps.messages.by_raw_sha256(digest) if digest else None
        attempts = 0
        parked = False
        if message is not None:
            attempts = deps.messages.mark_attempt(message.id, error=type(exc).__name__)
            parked = attempts >= _MAX_FAILED_ATTEMPTS
            if parked:
                deps.messages.mark_status(
                    message.id, "failed", error="parked_after_3_attempts", attempts=attempts
                )
        deps.audit.append(
            f"agent:{run_id}",
            "pipeline.failed",
            "run",
            run_id,
            {
                "error": type(exc).__name__,
                "message": str(exc)[:200],
                "attempts": attempts,
                "parked": parked,
                "account_id": account_id,
            },
            ts=deps.clock.now(),
        )

    def _lock_for(self, thread_id: str) -> threading.Lock:
        with self._lock_registry:
            lock = self._locks.get(thread_id)
            if lock is None:
                lock = threading.Lock()
                self._locks[thread_id] = lock
            return lock


__all__ = ["PipelineRunner", "RecordingEventBus", "RunResult"]
