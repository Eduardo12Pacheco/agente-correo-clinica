"""Evaluation history endpoints (read-only in T16; POST arrives in T21)."""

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
    EvalResultOut,
    EvalRunDetail,
    EvalRunList,
    EvalRunOut,
)
from clinic_email_agent.adapters.container import Container

router = APIRouter(tags=["eval"])


def _run(record) -> EvalRunOut:  # type: ignore[no-untyped-def]
    return EvalRunOut(
        id=record.id,
        started_at=record.started_at,
        model=record.model,
        provider=record.provider,
        summary=record.summary,
    )


@router.get("/eval/runs", response_model=EvalRunList)
def list_runs(
    limit: int = 20,
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> EvalRunList:
    """Most recent evaluation runs (read only until T21 enables POST)."""
    records = container.eval_repo.list_runs(limit=max(1, min(limit, 100)))
    return EvalRunList(items=[_run(record) for record in records])


@router.get("/eval/runs/{run_id}", response_model=EvalRunDetail)
def get_run(
    run_id: str,
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> EvalRunDetail:
    """One evaluation run with its scenario results."""
    record = container.eval_repo.get_run(run_id)
    if record is None:
        raise problem(
            status.HTTP_404_NOT_FOUND,
            title="Evaluation run not found",
            code="eval_run_not_found",
            detail=run_id,
        )
    results = container.eval_repo.results(run_id)
    return EvalRunDetail(
        run=_run(record),
        results=[
            EvalResultOut(
                scenario_id=item.scenario_id,
                passed=item.passed,
                detail=item.detail,
                latency_ms=item.latency_ms,
            )
            for item in results
        ],
    )


__all__ = ["router"]
