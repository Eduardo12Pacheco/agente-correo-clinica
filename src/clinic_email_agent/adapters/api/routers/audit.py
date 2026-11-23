"""Audit chain endpoints: filters, verification and CSV export (D34)."""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import Response

from clinic_email_agent.adapters.api.deps import (
    COMMON_ROLES,
    get_container,
    problem,
    require_roles,
)
from clinic_email_agent.adapters.api.schemas import (
    AuditEventOut,
    AuditList,
    ChainStatusOut,
    ChainSummaryOut,
)
from clinic_email_agent.adapters.container import Container
from clinic_email_agent.domain.enums import Role

router = APIRouter(tags=["audit"])


def _parse_moment(value: str | None, label: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError as exc:
        raise problem(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            title=f"Invalid {label}",
            code="invalid_datetime",
            detail=value,
        ) from exc


def _selected(
    container: Container,
    *,
    event: str | None,
    actor: str | None,
    ticket: str | None,
    from_: datetime | None,
    to: datetime | None,
) -> list[AuditEventOut]:
    rows = container.audit.tail(limit=10_000)
    result: list[AuditEventOut] = []
    for row in rows:
        if event and row.event != event:
            continue
        if actor and row.actor != actor:
            continue
        if ticket and ticket not in {row.subject_id, str(row.payload.get("ticket", ""))}:
            continue
        if from_ is not None and row.ts < from_:
            continue
        if to is not None and row.ts > to:
            continue
        result.append(
            AuditEventOut(
                seq=row.seq,
                ts=row.ts,
                actor=row.actor,
                event=row.event,
                subject_type=row.subject_type,
                subject_id=row.subject_id,
                hash=row.hash,
                prev_hash=row.prev_hash,
                payload=row.payload,
            )
        )
    return result


@router.get("/audit", response_model=AuditList)
def list_audit(
    event: str | None = None,
    actor: str | None = None,
    ticket: str | None = None,
    from_: str | None = Query(default=None, alias="from"),
    to: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> AuditList:
    """Append-only events filtered by event, actor, ticket and time."""
    rows = _selected(
        container,
        event=event,
        actor=actor,
        ticket=ticket,
        from_=_parse_moment(from_, "from"),
        to=_parse_moment(to, "to"),
    )
    ordered = list(reversed(rows))[:limit]
    chain = container.audit.verify()
    return AuditList(
        items=ordered,
        chain=ChainSummaryOut(
            intact=chain.ok,
            events=chain.events,
            first_bad_seq=chain.broken_at,
        ),
    )


@router.get("/audit/verify", response_model=ChainStatusOut)
def verify_audit(
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(Role.ADMIN)),
) -> ChainStatusOut:
    """Recompute the hash chain (admin only)."""
    result = container.audit.verify()
    return ChainStatusOut(
        ok=result.ok,
        events=result.events,
        broken_at=result.broken_at,
        detail=result.detail,
    )


@router.get("/audit/export.csv")
def export_audit(
    event: str | None = None,
    actor: str | None = None,
    ticket: str | None = None,
    from_: str | None = Query(default=None, alias="from"),
    to: str | None = None,
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> Response:
    """Download the filtered audit trail as CSV."""
    rows = _selected(
        container,
        event=event,
        actor=actor,
        ticket=ticket,
        from_=_parse_moment(from_, "from"),
        to=_parse_moment(to, "to"),
    )
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["seq", "ts", "actor", "event", "subject_type", "subject_id", "hash"])
    for row in rows:
        writer.writerow(
            [
                row.seq,
                row.ts.isoformat(),
                row.actor,
                row.event,
                row.subject_type,
                row.subject_id,
                row.hash,
            ]
        )
    return Response(
        buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="audit.csv"'},
    )


__all__ = ["router"]
