"""Draft queue and approval endpoints (S35, D33)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, status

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
    attachment_out,
    dump_analysis,
    is_stale,
    parse_message,
    risk_level,
    run_for_message,
    ticket_for_message,
)
from clinic_email_agent.adapters.api.schemas import (
    CitationOut,
    DraftApproveRequest,
    DraftDetail,
    DraftList,
    DraftMessageOut,
    DraftRejectRequest,
    DraftSummary,
    DraftUpdateRequest,
    DraftUpdateResponse,
    ProposedActionOut,
    RevisionOut,
)
from clinic_email_agent.adapters.container import Container
from clinic_email_agent.application.ports.repositories import DraftRecord, MessageRecord
from clinic_email_agent.application.services.drafts import (
    DraftConflict,
    DraftValidationError,
)
from clinic_email_agent.domain.enums import RISK_LABELS_ES, DraftStatus, RiskFlag
from clinic_email_agent.domain.policy.classification import Clearance
from clinic_email_agent.domain.policy.output_filter import OutputFilter

router = APIRouter(tags=["drafts"], dependencies=[Depends(csrf_guard)])

_STALE_HOURS = 72


def _parse_status(value: str | None) -> DraftStatus | None:
    if value is None or value in {"", "all"}:
        return None
    try:
        return DraftStatus(value)
    except ValueError as exc:
        raise problem(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            title="Invalid draft status",
            code="invalid_status",
            detail=value,
        ) from exc


def _parse_flag(value: str | None) -> RiskFlag | None:
    if not value:
        return None
    try:
        return RiskFlag(value)
    except ValueError as exc:
        raise problem(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            title="Invalid risk flag",
            code="invalid_flag",
            detail=value,
        ) from exc


def _message(container: Container, draft: DraftRecord) -> MessageRecord | None:
    return container.messages.by_id(draft.message_id)


def _reply_recipients(message: MessageRecord | None) -> list[str]:
    """A reply goes to the inbound sender, not to the clinic mailbox."""
    if message is None:
        return []
    if message.direction == "in":
        return [message.from_addr] if message.from_addr else []
    return list(message.to)


def _reply_cc(message: MessageRecord | None) -> list[str]:
    """Replies do not keep the clinic mailbox in Cc."""
    if message is None or message.direction == "in":
        return []
    return list(message.cc)


def _summary(container: Container, draft: DraftRecord) -> DraftSummary:
    message = _message(container, draft)
    ticket = ticket_for_message(container, message)
    analysis = analysis_for(container, draft.message_id)
    revisions = container.drafts.revisions(draft.id)
    now = container.clock.now()
    return DraftSummary(
        id=draft.id,
        thread_id=draft.thread_id,
        message_id=draft.message_id,
        ticket=ticket.number if ticket is not None else None,
        subject=draft.subject,
        from_addr=message.from_addr if message is not None else "",
        to=_reply_recipients(message),
        intent=analysis.intent if analysis is not None else None,
        status=draft.status.value,
        flags=[flag.value for flag in draft.flags],
        flag_labels=[RISK_LABELS_ES.get(flag, flag.value) for flag in draft.flags],
        confidence=draft.confidence,
        proposed_actions_count=len(draft.proposed_actions),
        created_at=draft.created_at,
        sla_due_at=ticket.sla_due_at if ticket is not None else None,
        sla_state=ticket.sla_state.value if ticket is not None else None,
        risk_level=risk_level(list(draft.flags)),
        stale=is_stale(draft.created_at, now, status=draft.status),
        revision_count=revisions[-1].rev if revisions else 0,
    )


def _matches(container: Container, draft: DraftRecord, term: str) -> bool:
    if not term:
        return True
    message = _message(container, draft)
    haystack = " ".join(
        [
            draft.subject,
            *(message.to if message is not None else []),
            *([message.from_addr] if message is not None else []),
        ]
    ).casefold()
    return term in haystack


def _detail(container: Container, draft: DraftRecord) -> DraftDetail:
    summary = _summary(container, draft)
    message = _message(container, draft)
    parsed = parse_message(container, message) if message is not None else None
    analysis = analysis_for(container, draft.message_id)
    revisions = container.drafts.revisions(draft.id)
    latest_diff = revisions[-1].diff if revisions else {}
    thread = container.threads.get(draft.thread_id)
    run_id = run_for_message(container, draft.message_id)
    trace = container.traces.by_run_id(run_id) if run_id else None
    return DraftDetail(
        id=draft.id,
        thread_id=draft.thread_id,
        message_id=draft.message_id,
        ticket=summary.ticket,
        patient_id=thread.patient_id if thread is not None else None,
        status=draft.status.value,
        subject=draft.subject,
        body_text=draft.body_text,
        recipients=_reply_recipients(message),
        cc=_reply_cc(message),
        in_reply_to=message.in_reply_to if message is not None else None,
        references=list(message.references) if message is not None else [],
        flags=summary.flags,
        flag_labels=summary.flag_labels,
        confidence=draft.confidence,
        policy=draft.policy,
        citations=[
            CitationOut(
                n=item.n,
                title=item.title,
                doc_id=item.doc_id,
                chunk_id=item.chunk_id,
                version=item.version,
                snippet=item.snippet,
            )
            for item in draft.citations
        ],
        proposed_actions=[
            ProposedActionOut(
                kind=item.kind.value if hasattr(item.kind, "value") else str(item.kind),
                args=item.args,
                human_text=item.human_text,
                risk=item.risk,
                idempotency_key=item.idempotency_key,
            )
            for item in draft.proposed_actions
        ],
        revisions=[
            RevisionOut(
                id=item.id,
                rev=item.rev,
                author_kind=item.author_kind,
                user_id=item.user_id,
                body_text=item.body_text,
                subject=item.subject,
                diff=item.diff,
                diff_stats=item.diff_stats,
                created_at=item.created_at,
            )
            for item in revisions
        ],
        message=DraftMessageOut(
            id=message.id,
            thread_id=message.thread_id,
            from_addr=message.from_addr,
            to=list(message.to),
            cc=list(message.cc),
            subject=message.subject,
            date=message.date,
            body_text=parsed.body_text if parsed is not None else "",
            quoted_text=parsed.quoted_text if parsed is not None else "",
            attachments=attachment_out(parsed),
        )
        if message is not None
        else None,
        analysis=dump_analysis(analysis),
        diff=latest_diff,
        sla_due_at=summary.sla_due_at,
        sla_state=summary.sla_state,
        risk_level=summary.risk_level,
        stale=summary.stale,
        can_approve=draft.status is DraftStatus.PENDING,
        run_id=run_id,
        trace_id=trace.id if trace is not None else None,
    )


def _clearance(container: Container, message: MessageRecord | None) -> Clearance:
    if message is None:
        return Clearance(verified_patient_id=None)
    # An inbound message is sent by the patient; an outbound copy is addressed
    # to the patient. Both resolve to the same clearance for operator edits.
    candidates = [*message.to, message.from_addr]
    for address in candidates:
        if not address:
            continue
        patient = container.patients.by_email(address)
        if patient is not None:
            return Clearance(verified_patient_id=patient.id, guardian_of=None)
    return Clearance(verified_patient_id=None)


def _filter(container: Container, message: MessageRecord | None) -> OutputFilter:
    return container.output_filter


def _reject_filtered(container: Container, message: MessageRecord | None, body: str) -> None:
    verdict = _filter(container, message).check(body, clearance=_clearance(container, message))
    if not verdict.allowed:
        raise problem(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            title="Output blocked",
            code="output_blocked",
            detail=", ".join(
                sorted(
                    {
                        str(getattr(violation.code, "value", violation.code))
                        for violation in verdict.violations
                    }
                )
            ),
        )


def _require(container: Container, draft_id: str) -> DraftRecord:
    draft = container.drafts.get(draft_id)
    if draft is None:
        raise problem(
            status.HTTP_404_NOT_FOUND,
            title="Draft not found",
            code="draft_not_found",
            detail=draft_id,
        )
    return draft


@router.get("/drafts", response_model=DraftList)
def list_drafts(
    status_filter: str | None = Query(default=None, alias="status"),
    flag: str | None = None,
    q: str | None = None,
    cursor: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> DraftList:
    """Approval queue filtered by status, risk flag and free text."""
    drafts = container.drafts.list(
        status=_parse_status(status_filter),
        flag=_parse_flag(flag),
        limit=500,
    )
    term = (q or "").strip().casefold()
    filtered = [draft for draft in drafts if _matches(container, draft, term)]
    page = filtered[:limit]
    return DraftList(items=[_summary(container, draft) for draft in page])


@router.get("/drafts/{draft_id}", response_model=DraftDetail)
def get_draft(
    draft_id: str,
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> DraftDetail:
    """Draft, revisions, proposed actions, flags and the original message."""
    return _detail(container, _require(container, draft_id))


@router.put("/drafts/{draft_id}", response_model=DraftUpdateResponse)
def update_draft(
    draft_id: str,
    payload: DraftUpdateRequest,
    container: Container = Depends(get_container),
    session: AuthSession = Depends(require_roles(*COMMON_ROLES)),
) -> DraftUpdateResponse:
    """Save an operator revision after the output filter accepts the text."""
    draft = _require(container, draft_id)
    if draft.status is not DraftStatus.PENDING:
        raise problem(
            status.HTTP_409_CONFLICT,
            title="Draft is not pending",
            code="draft_conflict",
            detail=draft.status.value,
        )
    message = _message(container, draft)
    _reject_filtered(container, message, payload.body_text)
    try:
        result = container.draft_service.save_revision(
            draft_id,
            user=session.username,
            body_text=payload.body_text,
            subject=payload.subject,
        )
    except DraftConflict as exc:
        raise problem(
            status.HTTP_409_CONFLICT,
            title="Draft is not pending",
            code="draft_conflict",
            detail=str(exc),
        ) from exc
    return DraftUpdateResponse(
        revision=result.revision,
        diff=result.diff,
        stats=result.stats,
        warnings=result.warnings,
    )


@router.post("/drafts/{draft_id}/approve", response_model=DraftDetail)
def approve_draft(
    draft_id: str,
    payload: DraftApproveRequest,
    container: Container = Depends(get_container),
    session: AuthSession = Depends(require_roles(*COMMON_ROLES)),
) -> DraftDetail:
    """Approve and send, running proposed actions after the output filter."""
    draft = _require(container, draft_id)
    if draft.status is not DraftStatus.PENDING:
        raise problem(
            status.HTTP_409_CONFLICT,
            title="Draft is not pending",
            code="draft_conflict",
            detail=draft.status.value,
        )
    message = _message(container, draft)
    final_body = payload.body_text if payload.body_text is not None else draft.body_text
    _reject_filtered(container, message, final_body)
    try:
        container.draft_service.approve(
            draft_id,
            user=session.username,
            body_text=payload.body_text,
            subject=payload.subject,
            acknowledged_flags=payload.acknowledged_flags,
        )
    except DraftConflict as exc:
        raise problem(
            status.HTTP_409_CONFLICT,
            title="Draft is not pending",
            code="draft_conflict",
            detail=str(exc),
        ) from exc
    except DraftValidationError as exc:
        code = "flags_not_acknowledged" if "risk flags" in str(exc) else "draft_validation_error"
        raise problem(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            title="Draft validation failed",
            code=code,
            detail=str(exc),
        ) from exc
    return _detail(container, _require(container, draft_id))


@router.post("/drafts/{draft_id}/reject", response_model=DraftDetail)
def reject_draft(
    draft_id: str,
    payload: DraftRejectRequest,
    container: Container = Depends(get_container),
    session: AuthSession = Depends(require_roles(*COMMON_ROLES)),
) -> DraftDetail:
    """Reject a pending draft; a reason of at least five characters is required."""
    draft = _require(container, draft_id)
    if draft.status is not DraftStatus.PENDING:
        raise problem(
            status.HTTP_409_CONFLICT,
            title="Draft is not pending",
            code="draft_conflict",
            detail=draft.status.value,
        )
    try:
        container.draft_service.reject(
            draft_id,
            user=session.username,
            reason=payload.reason,
            handoff=payload.handoff,
        )
    except DraftConflict as exc:
        raise problem(
            status.HTTP_409_CONFLICT,
            title="Draft is not pending",
            code="draft_conflict",
            detail=str(exc),
        ) from exc
    except DraftValidationError as exc:
        raise problem(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            title="Invalid rejection",
            code="invalid_reason",
            detail=str(exc),
        ) from exc
    return _detail(container, _require(container, draft_id))


__all__ = ["router"]
