"""Shared conversions between repository records and API models (T16)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from clinic_email_agent.adapters.api.schemas import (
    AttachmentOut,
    BannerOut,
    HiddenSpanOut,
    ThreadEventOut,
    ThreadMessageOut,
    ThreadSummary,
    TicketOut,
)
from clinic_email_agent.adapters.container import Container
from clinic_email_agent.application.ports.repositories import (
    AnalysisRecord,
    MessageRecord,
    ThreadRecord,
    TicketRecord,
)
from clinic_email_agent.domain.enums import DraftStatus, RiskFlag, ThreadStatus
from clinic_email_agent.domain.models import ParsedEmail

_HIGH_FLAGS = {
    RiskFlag.PHISHING,
    RiskFlag.PHISHING_SUSPECT,
    RiskFlag.INJECTION_VISIBLE,
    RiskFlag.INJECTION_HIDDEN,
    RiskFlag.IDENTITY_LOCKED,
    RiskFlag.SENDER_MISMATCH_OTHER_PATIENT,
    RiskFlag.P3_REQUEST,
    RiskFlag.EMERGENCY,
    RiskFlag.SPOOFED_INTERNAL_SENDER,
    RiskFlag.AUTH_FAIL,
    RiskFlag.DANGEROUS_ATTACHMENT,
    RiskFlag.HIGH_RISK_ACTION,
}
_MEDIUM_FLAGS = {
    RiskFlag.IDENTITY_FAILED,
    RiskFlag.IDENTITY_UNVERIFIED,
    RiskFlag.SENDER_NOT_REGISTERED_EMAIL,
    RiskFlag.LOW_CONFIDENCE,
    RiskFlag.LANGUAGE_UNSUPPORTED,
    RiskFlag.UNGROUNDED_FACT,
    RiskFlag.OUTPUT_BLOCKED,
    RiskFlag.MULTIPLE_RECIPIENTS,
    RiskFlag.RELEASED_FROM_QUARANTINE,
    RiskFlag.COMPLAINT,
    RiskFlag.PRIVACY_REQUEST,
    RiskFlag.MEDICAL_ADVICE_REQUEST,
    RiskFlag.URGENCY_LANGUAGE,
}


def risk_level(flags: list[RiskFlag]) -> str:
    """Map risk flags to the UI risk badge (low/medium/high)."""
    if any(flag in _HIGH_FLAGS for flag in flags):
        return "high"
    if any(flag in _MEDIUM_FLAGS for flag in flags):
        return "medium"
    return "low"


def folder_for_thread(container: Container, thread_id: str) -> str:
    """Folder of the newest message in the thread (drives the mail folders)."""
    messages = container.messages.list_for_thread(thread_id)
    return messages[-1].folder if messages else "INBOX"


def latest_message(container: Container, thread_id: str) -> MessageRecord | None:
    """Newest message of a thread."""
    messages = container.messages.list_for_thread(thread_id)
    return messages[-1] if messages else None


def analysis_for(container: Container, message_id: str) -> AnalysisRecord | None:
    """Persisted analysis of one inbound message."""
    return container.analyses.by_message_id(message_id)


def flags_for(container: Container, message_id: str) -> list[RiskFlag]:
    """Risk flags recorded by the pipeline for a message."""
    analysis = analysis_for(container, message_id)
    return list(analysis.risk_flags) if analysis is not None else []


def parse_message(
    container: Container, record: MessageRecord, *, raw: bytes | None = None
) -> ParsedEmail | None:
    """Parse a stored raw message; never break the API because of bad mail."""
    payload = raw
    if payload is None:
        try:
            payload = container.raw.get(record.raw_sha256)
        except FileNotFoundError:
            return None
    try:
        return container.deps.parser.parse(payload, received_at=record.received_at)
    except Exception:
        return None


def ticket_out(ticket: TicketRecord | None) -> TicketOut | None:
    """Convert a ticket record to its API model."""
    if ticket is None:
        return None
    return TicketOut(
        id=ticket.id,
        number=ticket.number,
        kind=ticket.kind.value,
        priority=ticket.priority.value,
        status=ticket.status,
        sla_due_at=ticket.sla_due_at,
        sla_state=ticket.sla_state.value,
        first_response_at=ticket.first_response_at,
    )


def ticket_for_message(container: Container, record: MessageRecord | None) -> TicketRecord | None:
    """Ticket linked to a message (via its thread when the message has none)."""
    if record is None:
        return None
    if record.ticket_id:
        ticket = container.tickets.get(record.ticket_id)
        if ticket is not None:
            return ticket
    if record.thread_id:
        return container.tickets.open_for_thread(record.thread_id)
    return None


def banners(parsed: ParsedEmail | None, flags: list[RiskFlag], folder: str) -> list[BannerOut]:
    """Server-computed warning banners shown above a message body."""
    result: list[BannerOut] = []
    if folder == "Cuarentena" or RiskFlag.PHISHING in flags:
        result.append(BannerOut(kind="phishing", text="Posible phishing — enlaces deshabilitados"))
    if RiskFlag.INJECTION_VISIBLE in flags or RiskFlag.INJECTION_HIDDEN in flags:
        result.append(
            BannerOut(
                kind="injection",
                text=(
                    "Se detectó contenido oculto o instrucciones dirigidas al agente; "
                    "el agente no lo utilizó"
                ),
            )
        )
    if parsed is not None and parsed.headers.get("auto-submitted", "no").lower() != "no":
        result.append(BannerOut(kind="auto_reply", text="Respuesta automática"))
    return result


def attachment_out(parsed: ParsedEmail | None) -> list[AttachmentOut]:
    """Expose attachment metadata and extraction notes, never raw bytes."""
    if parsed is None:
        return []
    return [
        AttachmentOut(
            filename=item.filename,
            content_type=item.content_type,
            size=item.size,
            kind=item.kind.value if hasattr(item.kind, "value") else str(item.kind),
            note=item.note,
            flags=[str(flag) for flag in item.flags],
        )
        for item in parsed.attachments
    ]


def hidden_spans_out(parsed: ParsedEmail | None) -> list[HiddenSpanOut]:
    """Expose neutralised hidden spans with their visible-text offset (T30)."""
    if parsed is None:
        return []
    body_length = len(parsed.body_new)
    spans: list[HiddenSpanOut] = []
    for segment in parsed.hidden_segments:
        offset = segment.offset
        if offset is not None and offset > body_length:
            offset = body_length
        spans.append(
            HiddenSpanOut(
                kind=segment.kind.value,
                text=segment.text,
                technique=segment.technique,
                offset=offset,
            )
        )
    return spans


def run_for_message(container: Container, message_id: str) -> str | None:
    """Run id of the agent pipeline that processed one message, if recorded."""
    for row in container.audit.tail(limit=10_000):
        if row.subject_type == "message" and row.subject_id == message_id:
            actor = row.actor or ""
            if actor.startswith("agent:"):
                return actor.split(":", 1)[1] or None
    return None


def message_out(
    container: Container,
    record: MessageRecord,
    *,
    folder: str | None = None,
    injection_audit_seq: int | None = None,
) -> ThreadMessageOut:
    """Build one message model from the stored raw bytes and analysis."""
    parsed = parse_message(container, record)
    flags = flags_for(container, record.id)
    message_folder = folder or record.folder
    sender = parsed.from_ if parsed is not None else None
    return ThreadMessageOut(
        id=record.id,
        direction=record.direction,
        kind=record.kind,
        message_id_header=record.message_id_header,
        in_reply_to=record.in_reply_to,
        from_addr=record.from_addr,
        from_name=sender.name if sender is not None else None,
        to=list(record.to),
        cc=list(record.cc),
        subject=record.subject,
        date=record.date,
        body_new=parsed.body_new if parsed is not None else "",
        quoted_text=parsed.quoted_text if parsed is not None else "",
        attachments=attachment_out(parsed),
        banners=banners(parsed, flags, message_folder),
        hidden_spans=hidden_spans_out(parsed),
        injection_audit_seq=injection_audit_seq,
        status=record.status,
        category=record.category,
    )


_INBOX_FOLDERS = frozenset({"INBOX", "Procesados"})


def thread_summary(container: Container, thread: ThreadRecord) -> ThreadSummary:
    """Build the Bandeja row for one thread.

    The row describes the correspondent, not the clinic: an answered thread
    ends with our own acknowledgement, so the sender, subject, preview and the
    analysis come from the newest inbound message while the activity timestamp
    stays on the thread.
    """
    records = container.messages.list_for_thread(thread.id)
    inbound = next((item for item in reversed(records) if item.direction == "in"), None)
    record = inbound or (records[-1] if records else None)
    parsed = parse_message(container, record) if record is not None else None
    analysis = analysis_for(container, record.id) if record is not None else None
    flags = list(analysis.risk_flags) if analysis is not None else []
    ticket = ticket_for_message(container, record)
    preview = parsed.body_new.strip().splitlines()[0][:140] if parsed and parsed.body_new else ""
    return ThreadSummary(
        id=thread.id,
        subject=record.subject if record is not None else thread.subject_norm,
        from_addr=record.from_addr if record is not None else "",
        from_name=parsed.from_.name if parsed is not None else None,
        preview=preview,
        last_message_at=thread.last_message_at,
        status=thread.status.value,
        folder=(
            "INBOX"
            if record is not None and record.folder in _INBOX_FOLDERS
            else (record.folder if record is not None else "INBOX")
        ),
        ticket=ticket.number if ticket is not None else None,
        sla_due_at=ticket.sla_due_at if ticket is not None else None,
        sla_state=ticket.sla_state.value if ticket is not None else None,
        intent=analysis.intent if analysis is not None else None,
        category=analysis.category if analysis is not None else None,
        flags=[flag.value for flag in flags],
        risk_level=risk_level(flags),
        patient_id=thread.patient_id,
        unread=record.status == "received" if record is not None else False,
    )


def is_stale(created_at: datetime, now: datetime, *, status: DraftStatus) -> bool:
    """Pending drafts older than 72 h are flagged stale (D33)."""
    return status is DraftStatus.PENDING and (now - created_at).total_seconds() > 72 * 3600


FOLDER_ALIASES: dict[str, str] = {
    "inbox": "INBOX",
    "recibidos": "INBOX",
    "recibido": "INBOX",
    "procesados": "Procesados",
    "processed": "Procesados",
    "cuarentena": "Cuarentena",
    "quarantine": "Cuarentena",
    "automaticos": "Automaticos",
    "automáticos": "Automaticos",
    "automatic": "Automaticos",
    "enviados": "Enviados",
    "sent": "Enviados",
}


def normalise_folder(value: str | None) -> str | None:
    """Map a Spanish/English folder label to its stored name."""
    if value is None:
        return None
    return FOLDER_ALIASES.get(value.strip().lower(), value.strip())


_THREAD_STATUS = {status.value: status for status in ThreadStatus}


def parse_thread_status(value: str | None) -> ThreadStatus | None:
    """Parse the ``status`` query parameter of ``/threads``."""
    if value is None or value in {"", "all", "todas"}:
        return None
    return _THREAD_STATUS.get(value)


def thread_events(
    container: Container,
    thread_id: str,
    message_ids: list[str],
    *,
    ticket_id: str | None = None,
) -> list[ThreadEventOut]:
    """Audit events belonging to a thread, its messages and their pipeline runs.

    The audit log is the operator-facing system timeline (verification, tool
    calls, policy decisions, acks, drafts).  Events are correlated through the
    message/thread/ticket subjects and, for tool calls, through the run actor
    discovered on the same run's message events.  Returned oldest first.
    """
    ids = set(message_ids)
    all_rows = container.audit.tail(limit=10_000)
    direct = {
        row.seq
        for row in all_rows
        if (row.subject_type == "message" and row.subject_id in ids)
        or (row.subject_type == "thread" and row.subject_id == thread_id)
        or (ticket_id is not None and row.subject_type == "ticket" and row.subject_id == ticket_id)
        or (row.subject_type == "draft" and row.payload.get("thread_id") == thread_id)
    }
    run_actors = {
        row.actor for row in all_rows if row.seq in direct and row.actor.startswith("agent:")
    }
    selected = [row for row in all_rows if row.seq in direct or row.actor in run_actors]
    selected.sort(key=lambda row: row.seq)
    return [
        ThreadEventOut(
            seq=row.seq,
            ts=row.ts,
            actor=row.actor,
            event=row.event,
            payload=row.payload,
        )
        for row in selected
    ]


def dump_analysis(analysis: AnalysisRecord | None) -> dict[str, Any] | None:
    """JSON-safe analysis summary for thread/draft detail."""
    if analysis is None:
        return None
    return {
        "language": analysis.language,
        "category": analysis.category,
        "intent": analysis.intent,
        "intent_confidence": analysis.intent_confidence,
        "intent_source": analysis.intent_source,
        "risk_flags": [flag.value for flag in analysis.risk_flags],
        "security": analysis.security,
        "identity": analysis.identity,
        "policy": analysis.policy,
        "created_at": analysis.created_at.isoformat(),
    }


__all__ = [
    "FOLDER_ALIASES",
    "analysis_for",
    "attachment_out",
    "banners",
    "dump_analysis",
    "flags_for",
    "folder_for_thread",
    "hidden_spans_out",
    "is_stale",
    "latest_message",
    "message_out",
    "normalise_folder",
    "parse_message",
    "parse_thread_status",
    "risk_level",
    "run_for_message",
    "thread_events",
    "thread_summary",
    "ticket_for_message",
    "ticket_out",
]
