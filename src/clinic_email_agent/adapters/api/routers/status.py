"""Health, readiness and console status endpoints (D35)."""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text

from clinic_email_agent import __version__
from clinic_email_agent.adapters.api.deps import COMMON_ROLES, get_container, require_roles
from clinic_email_agent.adapters.api.schemas import (
    CountersOut,
    HealthOut,
    MailboxStatusOut,
    ModelPill,
    ReadyOut,
    SlaSummaryOut,
    StatusOut,
)
from clinic_email_agent.adapters.container import Container
from clinic_email_agent.adapters.persistence.db import is_up_to_date
from clinic_email_agent.domain.enums import DraftStatus, SlaState

health_router = APIRouter(tags=["health"])
router = APIRouter(tags=["status"])


def _database_ok(container: Container) -> bool:
    try:
        with container.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def _kb_status(container: Container) -> tuple[str, str]:
    connection = container._kb_connection
    if connection is None:
        return "missing", "unknown"
    try:
        chunks = connection.execute("SELECT COUNT(*) FROM kb_chunks").fetchone()
        meta = connection.execute(
            "SELECT value FROM kb_meta WHERE key = 'backend:public'"
        ).fetchone()
    except sqlite3.Error:
        return "missing", "unknown"
    index = "ok" if chunks is not None and chunks[0] else "missing"
    backend = str(meta[0]) if meta is not None else "brute-force"
    return index, backend


@health_router.get("/health", response_model=HealthOut)
def health() -> HealthOut:
    """Liveness probe: the process answers."""
    return HealthOut(version=__version__)


@health_router.get("/ready", response_model=ReadyOut)
def ready(container: Container = Depends(get_container)) -> ReadyOut | JSONResponse:
    """Readiness probe: DB, migrations, KB index and model (503 when not ready)."""
    database = "ok" if _database_ok(container) else "error"
    migrations = "ok" if is_up_to_date(container.engine) else "behind"
    kb_index, vector_index = _kb_status(container)
    model_health = container.llm.health()
    payload = ReadyOut(
        db=database,
        migrations=migrations,
        kb_index=kb_index,
        vector_index=vector_index,
        model="ok" if model_health.ok else "unavailable",
    )
    if database != "ok" or migrations != "ok":
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "type": "about:blank",
                "title": "Service not ready",
                "status": 503,
                "detail": "The database is not migrated to head.",
                "code": "not_ready",
            },
            media_type="application/problem+json",
        )
    return payload


@router.get("/sla/summary", response_model=SlaSummaryOut)
def sla_summary(
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> SlaSummaryOut:
    """Counts of open tickets per SLA state."""
    container.sla.refresh(container.clock.now())
    summary = container.sla.summary()
    return SlaSummaryOut(
        on_time=summary.on_time,
        at_risk=summary.at_risk,
        breached=summary.breached,
    )


@router.get("/status", response_model=StatusOut)
def console_status(
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> StatusOut:
    """Model pill, mailbox connection and counters for the top bar."""
    now = container.clock.now()
    delta = container.sla.refresh(now)
    del delta
    open_tickets = container.tickets.list_open()
    pending = container.drafts.list(status=DraftStatus.PENDING, limit=500)
    health = container.llm.health()
    mailbox = container.mailbox.status()
    return StatusOut(
        model=ModelPill(
            ok=health.ok,
            provider=health.provider or container.settings.llm_provider,
            model=health.model or container.settings.llm_model,
            detail=health.detail,
        ),
        mailbox=MailboxStatusOut(
            account_id=mailbox.account_id,
            connected=mailbox.connected,
            mode=mailbox.mode,
            last_ok_at=mailbox.last_ok_at,
            last_error=mailbox.last_error,
        ),
        counters=CountersOut(
            pending_drafts=len(pending),
            at_risk=sum(1 for ticket in open_tickets if ticket.sla_state is SlaState.AT_RISK),
            breached=sum(1 for ticket in open_tickets if ticket.sla_state is SlaState.BREACHED),
        ),
        demo=container.settings.synthetic_data,
        clock=now,
        version=__version__,
    )


__all__ = ["health_router", "router"]
