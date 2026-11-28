"""Background pipeline jobs used by the simulator endpoints (S2)."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any

from fastapi import FastAPI

from clinic_email_agent.adapters.container import Container
from clinic_email_agent.application.graph.runner import RunResult

logger = logging.getLogger(__name__)


def run_pipeline(
    container: Container,
    raw: bytes,
    *,
    account_id: str,
    run_id: str | None = None,
    settings_override: dict[str, Any] | None = None,
    received_at: datetime | None = None,
) -> RunResult:
    """Run the graph once for a raw message (safe inside a worker thread)."""
    return container.runner.run(
        raw,
        account_id=account_id,
        received_at=received_at or container.clock.now(),
        run_id=run_id,
        settings_override=settings_override,
    )


def submit_pipeline(
    app: FastAPI,
    raw: bytes,
    *,
    account_id: str,
    run_id: str | None = None,
    settings_override: dict[str, Any] | None = None,
    received_at: datetime | None = None,
) -> str:
    """Submit one pipeline run to the app's single-worker executor."""
    identifier = run_id or str(uuid.uuid4())
    container: Container = app.state.container
    app.state.executor.submit(
        _guarded_run,
        container,
        raw,
        account_id,
        identifier,
        settings_override,
        received_at,
    )
    return identifier


def _guarded_run(
    container: Container,
    raw: bytes,
    account_id: str,
    run_id: str,
    settings_override: dict[str, Any] | None,
    received_at: datetime | None = None,
) -> None:
    try:
        run_pipeline(
            container,
            raw,
            account_id=account_id,
            run_id=run_id,
            settings_override=settings_override,
            received_at=received_at,
        )
    except Exception:
        logger.exception("background pipeline run failed", extra={"run_id": run_id})


__all__ = ["run_pipeline", "submit_pipeline"]
