"""Tracing service tests (S45, D34)."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from clinic_email_agent.adapters.persistence import repositories
from clinic_email_agent.adapters.persistence.db import open_engine, run_migrations, session_factory
from clinic_email_agent.application.services.tracing import TracingService
from clinic_email_agent.domain.clock import FixedClock

TZ = ZoneInfo("America/Guayaquil")
NOW = datetime(2026, 12, 1, 9, 0, tzinfo=TZ)


class TickingClock:
    def __init__(self, start: datetime, step: timedelta = timedelta(milliseconds=5)) -> None:
        self._now = start
        self._step = step

    def now(self) -> datetime:
        current = self._now
        self._now = self._now + self._step
        return current


@pytest.fixture
def traces(tmp_path: Path) -> repositories.SqlTraceRepo:
    engine = open_engine(tmp_path / "traces.sqlite")
    run_migrations(engine)
    return repositories.SqlTraceRepo(session_factory(engine))


def test_run_lifecycle_and_spans(traces) -> None:
    service = TracingService(traces, TickingClock(NOW))
    trace_id = service.start_run("run-1", message_id="m1", model="fake")
    with service.span("run-1", "ingest") as handle:
        handle.detail = {"size": 42}
    with service.span("run-1", "classify") as handle:
        handle.status = "error"
        handle.detail = {"error": "boom"}
    service.finish_run("run-1", outcome="auto_send", tokens_in=10, tokens_out=3)

    trace = service.get(trace_id)
    assert trace is not None
    assert trace.run_id == "run-1"
    assert trace.status == "ok"
    assert trace.outcome == "auto_send"
    assert trace.tokens_in == 10
    assert trace.tokens_out == 3
    spans = service.spans(trace_id)
    assert [span.node for span in spans] == ["ingest", "classify"]
    assert [span.seq for span in spans] == [0, 1]
    assert spans[0].detail == {"size": 42}
    assert spans[1].status == "error"
    assert all(span.duration_ms >= 0 for span in spans)
    assert service.by_run_id("run-1").id == trace_id


def test_finish_run_links_the_message_and_ticket(traces) -> None:
    service = TracingService(traces, TickingClock(NOW))
    trace_id = service.start_run("run-3")
    service.finish_run("run-3", status="ok", message_id="msg-9", ticket_id="ticket-4")
    trace = service.get(trace_id)
    assert trace is not None
    assert trace.message_id == "msg-9"
    assert trace.ticket_id == "ticket-4"


def test_span_records_failure_when_the_body_raises(traces) -> None:
    service = TracingService(traces, TickingClock(NOW))
    trace_id = service.start_run("run-2")
    with pytest.raises(RuntimeError), service.span("run-2", "draft"):
        raise RuntimeError("boom")
    span = service.spans(trace_id)[0]
    assert span.status == "error"
    assert span.detail["error"] == "boom"


def test_deterministic_durations_are_realistic_and_stable(traces, tmp_path) -> None:
    nodes = ["ingest", "triage", "classify", "compose_draft", "finalize"]
    service = TracingService(traces, FixedClock(NOW), deterministic_durations=True)
    trace_id = service.start_run("run-det")
    for node in nodes:
        with service.span("run-det", node):
            pass
    service.finish_run("run-det", outcome="queue")

    spans = service.spans(trace_id)
    durations = [span.duration_ms for span in spans]
    assert all(duration > 0 for duration in durations)
    assert len(set(durations)) > 1
    assert all(duration < 5_000 for duration in durations)
    trace = service.get(trace_id)
    assert trace is not None
    assert trace.finished_at is not None
    total_ms = int((trace.finished_at - trace.started_at).total_seconds() * 1000)
    assert total_ms == sum(durations)

    engine = open_engine(tmp_path / "traces-second.sqlite")
    run_migrations(engine)
    second = TracingService(
        repositories.SqlTraceRepo(session_factory(engine)),
        FixedClock(NOW),
        deterministic_durations=True,
    )
    second.start_run("run-det")
    for node in nodes:
        with second.span("run-det", node):
            pass
    second_trace = second.by_run_id("run-det")
    assert second_trace is not None
    assert [span.duration_ms for span in second.spans(second_trace.id)] == durations


def test_fixed_clock_without_deterministic_mode_keeps_zero_durations(traces) -> None:
    service = TracingService(traces, FixedClock(NOW))
    trace_id = service.start_run("run-fixed")
    with service.span("run-fixed", "ingest"):
        pass
    service.finish_run("run-fixed", outcome="queue")
    assert service.spans(trace_id)[0].duration_ms == 0
