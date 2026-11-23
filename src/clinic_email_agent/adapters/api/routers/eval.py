"""Evaluation history and on-demand runs (T21, S64)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field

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
from clinic_email_agent.adapters.eval import EvalEnvironment
from clinic_email_agent.application.eval.runner import EvalRunner
from clinic_email_agent.application.ports.repositories import EvalResultRecord, EvalRunRecord
from clinic_email_agent.domain.enums import Role

router = APIRouter(tags=["eval"])


class EvalRunRequest(BaseModel):
    """Optional overrides for one API-triggered evaluation run."""

    model_config = ConfigDict(extra="forbid")

    model: Literal["fake", "ollama", "openai"] | None = None
    only: list[str] = Field(default_factory=list)


def _run(record: Any) -> EvalRunOut:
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
    """Most recent evaluation runs."""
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


def _execute_run(
    request: Request,
    container: Container,
    run_id: str,
    model: str,
    only: list[str],
) -> None:
    """Run the suite inside the app executor and persist the report."""
    settings = container.settings.model_copy(update={"llm_provider": model})
    if model == "fake":
        settings = settings.model_copy(update={"embed_provider": "fake"})
    runner = EvalRunner(
        settings,
        container_factory=EvalEnvironment(),
        model=model,
        only=only or None,
        progress=container.events.publish,
    )
    try:
        report = runner.run()
    except Exception as exc:
        container.eval_repo.finish_run(
            run_id,
            {"error": type(exc).__name__, "detail": str(exc)[:300]},
        )
        container.events.publish(
            "eval.progress",
            {"run_id": run_id, "phase": "finished", "status": "failed"},
        )
        return
    for scenario in report.scenarios:
        container.eval_repo.add_result(
            EvalResultRecord(
                run_id=run_id,
                scenario_id=scenario.id,
                passed=scenario.passed,
                detail=scenario.detail,
                latency_ms=scenario.latency_ms,
            )
        )
    container.eval_repo.finish_run(
        run_id,
        report.metrics.model_dump(mode="json"),
    )
    container.events.publish(
        "eval.progress",
        {
            "run_id": run_id,
            "phase": "finished",
            "status": "ok",
            "passed": report.metrics.scenarios_passed,
            "total": report.metrics.scenarios_total,
        },
    )


@router.post("/eval/runs", response_model=EvalRunOut, status_code=status.HTTP_202_ACCEPTED)
def start_run(
    request_body: EvalRunRequest,
    request: Request,
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(Role.ADMIN)),
) -> EvalRunOut:
    """Start a full evaluation run in the background (admin only)."""
    model = request_body.model or container.settings.llm_provider
    run_id = str(uuid.uuid4())
    record = EvalRunRecord(
        id=run_id,
        started_at=datetime.now().astimezone(),
        model=model,
        provider=model,
        summary={},
    )
    container.eval_repo.create_run(record)
    request.app.state.executor.submit(
        _execute_run,
        request,
        container,
        run_id,
        model,
        request_body.only,
    )
    container.events.publish(
        "eval.progress",
        {"run_id": run_id, "phase": "started", "model": model},
    )
    return _run(record)


__all__ = ["router"]
