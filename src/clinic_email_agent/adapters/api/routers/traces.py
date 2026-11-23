"""Trace list and timeline endpoints (S45, D34)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status

from clinic_email_agent.adapters.api.deps import (
    COMMON_ROLES,
    get_container,
    problem,
    require_roles,
)
from clinic_email_agent.adapters.api.schemas import (
    TraceDetail,
    TraceList,
    TraceOut,
    TraceSpanOut,
)
from clinic_email_agent.adapters.container import Container

router = APIRouter(tags=["traces"])


def _trace(record) -> TraceOut:  # type: ignore[no-untyped-def]
    return TraceOut(
        id=record.id,
        run_id=record.run_id,
        message_id=record.message_id,
        ticket_id=record.ticket_id,
        status=record.status,
        started_at=record.started_at,
        finished_at=record.finished_at,
        tokens_in=record.tokens_in,
        tokens_out=record.tokens_out,
        model=record.model,
        outcome=record.outcome,
    )


@router.get("/traces", response_model=TraceList)
def list_traces(
    limit: int = 50,
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> TraceList:
    """Most recent pipeline runs."""
    records = container.traces.list_traces(limit=max(1, min(limit, 200)))
    return TraceList(items=[_trace(record) for record in records])


@router.get("/traces/{trace_id}", response_model=TraceDetail)
def get_trace(
    trace_id: str,
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> TraceDetail:
    """One run with its ordered node spans."""
    record = container.traces.get(trace_id)
    if record is None:
        raise problem(
            status.HTTP_404_NOT_FOUND,
            title="Trace not found",
            code="trace_not_found",
            detail=trace_id,
        )
    spans = container.traces.spans(trace_id)
    return TraceDetail(
        trace=_trace(record),
        spans=[
            TraceSpanOut(
                id=span.id,
                seq=span.seq,
                node=span.node,
                started_at=span.started_at,
                duration_ms=span.duration_ms,
                status=span.status,
                detail=span.detail,
            )
            for span in spans
        ],
    )


__all__ = ["router"]
