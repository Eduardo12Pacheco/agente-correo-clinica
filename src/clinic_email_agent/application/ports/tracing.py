"""Tracing port: one trace per pipeline run with timed node spans (S45)."""

from __future__ import annotations

from contextlib import AbstractContextManager
from typing import Any, Protocol

from clinic_email_agent.application.ports.repositories import TraceRecord, TraceSpanRecord


class SpanHandle(Protocol):
    """Mutable handle returned while a traced node is running."""

    @property
    def detail(self) -> dict[str, Any]: ...

    @detail.setter
    def detail(self, value: dict[str, Any]) -> None: ...

    @property
    def status(self) -> str: ...

    @status.setter
    def status(self, value: str) -> None: ...


class TracerPort(Protocol):
    """Application-facing tracer contract."""

    def start_run(
        self,
        run_id: str,
        *,
        message_id: str | None = None,
        ticket_id: str | None = None,
        model: str = "",
    ) -> str: ...

    def span(self, run_id: str, node: str) -> AbstractContextManager[SpanHandle]: ...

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
    ) -> None: ...

    def get(self, trace_id: str) -> TraceRecord | None: ...

    def by_run_id(self, run_id: str) -> TraceRecord | None: ...

    def spans(self, trace_id: str) -> list[TraceSpanRecord]: ...
