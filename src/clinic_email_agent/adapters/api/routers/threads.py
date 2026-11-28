"""Thread inbox endpoints: list, detail, operator takeover and folders (S54)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import PlainTextResponse

from clinic_email_agent.adapters.api.auth import AuthSession
from clinic_email_agent.adapters.api.deps import (
    COMMON_ROLES,
    csrf_guard,
    get_container,
    problem,
    require_roles,
)
from clinic_email_agent.adapters.api.helpers import (
    analysis_for,
    dump_analysis,
    latest_message,
    message_out,
    normalise_folder,
    parse_thread_status,
    run_for_message,
    thread_events,
    thread_summary,
    ticket_out,
)
from clinic_email_agent.adapters.api.jobs import submit_pipeline
from clinic_email_agent.adapters.api.schemas import (
    ThreadDetail,
    ThreadList,
    ThreadMoveRequest,
    ThreadSummary,
)
from clinic_email_agent.adapters.container import Container
from clinic_email_agent.application.ports.repositories import ThreadRecord
from clinic_email_agent.domain.enums import ThreadStatus

router = APIRouter(tags=["threads"], dependencies=[Depends(csrf_guard)])


def _matches(summary: ThreadSummary, *, folder: str | None, term: str) -> bool:
    if folder is not None and summary.folder.lower() != folder.lower():
        return False
    if not term:
        return True
    haystack = " ".join(
        [summary.subject, summary.from_addr, summary.from_name or "", summary.preview]
    ).casefold()
    return term in haystack


@router.get("/threads", response_model=ThreadList)
def list_threads(
    folder: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    q: str | None = None,
    patient_id: str | None = None,
    cursor: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    container: Container = Depends(get_container),
    _session: AuthSession = Depends(require_roles(*COMMON_ROLES)),
) -> ThreadList:
    """Filterable thread list for the Bandeja (folder, status and free text)."""
    container.sla.refresh(container.clock.now())
    since: datetime | None = None
    if cursor:
        try:
            since = datetime.fromisoformat(cursor)
        except ValueError as exc:
            raise problem(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                title="Invalid cursor",
                code="invalid_cursor",
                detail="The cursor is not an ISO-8601 timestamp.",
            ) from exc
    threads = container.threads.list(
        status=parse_thread_status(status_filter), cursor=since, limit=500
    )
    wanted_folder = normalise_folder(folder)
    term = (q or "").strip().casefold()
    summaries = [thread_summary(container, thread) for thread in threads]
    if patient_id:
        summaries = [item for item in summaries if item.patient_id == patient_id]
    if (folder or "").strip().lower() in {"cerrados", "closed"}:
        wanted_folder = None
        summaries = [item for item in summaries if item.status == ThreadStatus.CLOSED.value]
    filtered = [item for item in summaries if _matches(item, folder=wanted_folder, term=term)]
    page = filtered[:limit]
    next_cursor = page[-1].last_message_at.isoformat() if len(filtered) > limit else None
    return ThreadList(items=page, next_cursor=next_cursor)


@router.get("/threads/{thread_id}", response_model=ThreadDetail)
def get_thread(
    thread_id: str,
    container: Container = Depends(get_container),
    _session: AuthSession = Depends(require_roles(*COMMON_ROLES)),
) -> ThreadDetail:
    """Thread with parsed messages, banners, analysis and ticket."""
    thread = container.threads.get(thread_id)
    if thread is None:
        raise problem(
            status.HTTP_404_NOT_FOUND,
            title="Thread not found",
            code="thread_not_found",
            detail=thread_id,
        )
    records = container.messages.list_for_thread(thread_id)
    injection_seqs: dict[str, int] = {}
    for row in container.audit.tail(limit=10_000):
        if row.event == "guardrail.injection" and row.subject_type == "message":
            injection_seqs.setdefault(row.subject_id, row.seq)
    messages = [
        message_out(
            container,
            record,
            injection_audit_seq=injection_seqs.get(record.id),
        )
        for record in records
    ]
    # The newest analysis belongs to the newest *analysed* inbound message; the
    # last message of a thread is often the clinic's own acknowledgement.
    analysis = None
    analysed_message_id: str | None = None
    for record in reversed(records):
        candidate = analysis_for(container, record.id)
        if candidate is not None:
            analysis = candidate
            analysed_message_id = record.id
            break
    ticket = container.tickets.open_for_thread(thread_id)
    run_id = run_for_message(container, analysed_message_id) if analysed_message_id else None
    trace = container.traces.by_run_id(run_id) if run_id else None
    return ThreadDetail(
        thread=thread_summary(container, thread),
        messages=messages,
        analysis=dump_analysis(analysis),
        ticket=ticket_out(ticket),
        events=thread_events(
            container,
            thread_id,
            [record.id for record in records],
            ticket_id=ticket.id if ticket is not None else None,
        ),
        run_id=run_id,
        trace_id=trace.id if trace is not None else None,
    )


@router.post("/threads/{thread_id}/take", response_model=ThreadDetail)
def take_thread(
    thread_id: str,
    request: Request,
    container: Container = Depends(get_container),
    session: AuthSession = Depends(require_roles(*COMMON_ROLES)),
) -> ThreadDetail:
    """Assign the thread to the current operator (status ``human``)."""
    _require_thread(container, thread_id)
    container.threads.set_status(thread_id, ThreadStatus.HUMAN, owner_user_id=session.user.id)
    container.audit.append(
        session.username,
        "thread.updated",
        "thread",
        thread_id,
        {"action": "take", "status": ThreadStatus.HUMAN.value},
        ts=container.clock.now(),
    )
    request.app.state.event_bus.publish(
        "thread.updated", {"thread_id": thread_id, "status": "human"}
    )
    return get_thread(thread_id, container, session)


@router.post("/threads/{thread_id}/release", response_model=ThreadDetail)
def release_thread(
    thread_id: str,
    request: Request,
    container: Container = Depends(get_container),
    session: AuthSession = Depends(require_roles(*COMMON_ROLES)),
) -> ThreadDetail:
    """Give the thread back to the agent (status ``bot``)."""
    _require_thread(container, thread_id)
    container.threads.set_status(thread_id, ThreadStatus.BOT)
    container.audit.append(
        session.username,
        "thread.updated",
        "thread",
        thread_id,
        {"action": "release", "status": ThreadStatus.BOT.value},
        ts=container.clock.now(),
    )
    request.app.state.event_bus.publish("thread.updated", {"thread_id": thread_id, "status": "bot"})
    return get_thread(thread_id, container, session)


@router.post("/threads/{thread_id}/close", response_model=ThreadDetail)
def close_thread(
    thread_id: str,
    request: Request,
    container: Container = Depends(get_container),
    session: AuthSession = Depends(require_roles(*COMMON_ROLES)),
) -> ThreadDetail:
    """Close the thread."""
    _require_thread(container, thread_id)
    container.threads.set_status(thread_id, ThreadStatus.CLOSED)
    container.audit.append(
        session.username,
        "thread.updated",
        "thread",
        thread_id,
        {"action": "close", "status": ThreadStatus.CLOSED.value},
        ts=container.clock.now(),
    )
    request.app.state.event_bus.publish(
        "thread.updated", {"thread_id": thread_id, "status": "closed"}
    )
    return get_thread(thread_id, container, session)


@router.post("/threads/{thread_id}/move", response_model=ThreadDetail)
def move_thread(
    thread_id: str,
    payload: ThreadMoveRequest,
    request: Request,
    container: Container = Depends(get_container),
    session: AuthSession = Depends(require_roles(*COMMON_ROLES)),
) -> ThreadDetail:
    """Move a message between folders; releasing quarantine re-runs the pipeline."""
    _require_thread(container, thread_id)
    destination = normalise_folder(payload.folder) or payload.folder
    record = latest_message(container, thread_id)
    if record is None:
        raise problem(
            status.HTTP_409_CONFLICT,
            title="Empty thread",
            code="empty_thread",
            detail="The thread has no messages to move.",
        )
    releasing = record.folder == "Cuarentena" and destination.upper() == "INBOX"
    container.messages.move(record.id, destination)
    if not releasing:
        return get_thread(thread_id, container, session)

    container.messages.mark_status(record.id, "received", error="", attempts=0)
    container.audit.append(
        session.username,
        "mail.released",
        "message",
        record.id,
        {"thread_id": thread_id, "folder": destination},
        ts=container.clock.now(),
    )
    request.app.state.event_bus.publish(
        "mail.released", {"message_id": record.id, "thread_id": thread_id}
    )
    raw = container.raw.get(record.raw_sha256)
    submit_pipeline(
        request.app,
        raw,
        account_id=record.account_id,
        settings_override={"released_from_quarantine": True},
    )
    return get_thread(thread_id, container, session)


@router.get("/messages/{message_id}/source", response_class=PlainTextResponse)
def message_source(
    message_id: str,
    container: Container = Depends(get_container),
    _session: AuthSession = Depends(require_roles(*COMMON_ROLES)),
) -> PlainTextResponse:
    """Operator view of the raw message headers and body (P1 only)."""
    record = container.messages.by_id(message_id)
    if record is None:
        raise problem(
            status.HTTP_404_NOT_FOUND,
            title="Message not found",
            code="message_not_found",
            detail=message_id,
        )
    try:
        raw = container.raw.get(record.raw_sha256)
    except FileNotFoundError as exc:
        raise problem(
            status.HTTP_410_GONE,
            title="Raw message unavailable",
            code="raw_missing",
            detail="The stored .eml was removed (privacy erasure or retention).",
        ) from exc
    decoded = raw.decode("utf-8", errors="replace")
    return PlainTextResponse(decoded, media_type="text/plain; charset=utf-8")


def _require_thread(container: Container, thread_id: str) -> ThreadRecord:
    thread = container.threads.get(thread_id)
    if thread is None:
        raise problem(
            status.HTTP_404_NOT_FOUND,
            title="Thread not found",
            code="thread_not_found",
            detail=thread_id,
        )
    return thread


__all__ = ["router"]
