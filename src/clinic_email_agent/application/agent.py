"""Public SDK facade: ``ClinicMailAgent`` and the stable typed surface (S66, D50)."""

from __future__ import annotations

import importlib
from collections.abc import Iterator
from datetime import datetime
from email import message_from_bytes, policy
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import format_datetime, make_msgid, parsedate_to_datetime
from pathlib import Path
from typing import Any, cast

from pydantic import BaseModel, ConfigDict, Field

from clinic_email_agent.application.events import AgentEvent, agent_events
from clinic_email_agent.application.ports.audit import ChainStatus
from clinic_email_agent.application.ports.mail import MailboxPort, SenderPort
from clinic_email_agent.application.services.drafts import DraftService
from clinic_email_agent.domain.clock import CLINIC_TZ, Clock, ensure_aware
from clinic_email_agent.domain.enums import DraftStatus, RiskFlag

_STALE_AFTER_SECONDS = 72 * 3600
_CLINIC_ADDRESS = "citas@ceibo-dental.example"


class AttachmentInput(BaseModel):
    """One attachment created in memory for an :class:`InboundEmail`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    filename: str
    content: bytes = b""
    content_type: str = "application/octet-stream"


class InboundEmail(BaseModel):
    """Programmatic email accepted by :meth:`ClinicMailAgent.handle_email`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    from_: str
    to: list[str] = Field(default_factory=lambda: [_CLINIC_ADDRESS])
    subject: str = ""
    body: str
    headers: dict[str, str] = Field(default_factory=dict)
    attachments: list[AttachmentInput] = Field(default_factory=list)
    date: datetime | None = None

    def to_bytes(self) -> bytes:
        """Render the message as RFC 5322 bytes (MIME-safe, CRLF)."""
        message = EmailMessage(policy=SMTP)
        message["From"] = self.from_
        message["To"] = ", ".join(self.to)
        message["Subject"] = self.subject
        message["Date"] = format_datetime(self.date or datetime.now(tz=CLINIC_TZ))
        headers = {name.lower(): value for name, value in self.headers.items()}
        message_id = headers.pop("message-id", None) or make_msgid(domain="paciente.example")
        message["Message-ID"] = message_id
        for name, value in headers.items():
            message[name] = value
        message.set_content(self.body)
        for attachment in self.attachments:
            message.add_attachment(
                attachment.content,
                maintype=attachment.content_type.split("/", 1)[0],
                subtype=attachment.content_type.split("/", 1)[-1],
                filename=attachment.filename,
            )
        return message.as_bytes(policy=SMTP)


class HandleResult(BaseModel):
    """Result of processing one inbound email."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str
    message_id: str = ""
    ticket: str | None = None
    outcome: str = ""
    draft_id: str | None = None
    interrupted: bool = False
    subject: str = ""
    from_addr: str = ""
    category: str = ""
    intent: str = ""
    language: str = ""
    confidence: float = 0.0
    flags: list[str] = Field(default_factory=list)
    sla_due_at: str | None = None
    events: list[AgentEvent] = Field(default_factory=list)


class DraftView(BaseModel):
    """Read model of a queued draft for SDK consumers."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    thread_id: str
    ticket_id: str | None = None
    ticket_number: str | None = None
    message_id: str
    status: DraftStatus
    subject: str = ""
    body_text: str = ""
    flags: list[RiskFlag] = Field(default_factory=list)
    confidence: float = 0.0
    citations: list[dict[str, Any]] = Field(default_factory=list)
    proposed_actions: list[dict[str, Any]] = Field(default_factory=list)
    policy: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    sla_due_at: datetime | None = None
    stale: bool = False


def _draft_view(record: Any, *, now: datetime, ticket: Any | None = None) -> DraftView:
    created = ensure_aware(record.created_at)
    stale = (
        record.status is DraftStatus.PENDING
        and (now - created).total_seconds() > _STALE_AFTER_SECONDS
    )
    return DraftView(
        id=record.id,
        thread_id=record.thread_id,
        ticket_id=record.ticket_id,
        ticket_number=ticket.number if ticket is not None else None,
        message_id=record.message_id,
        status=record.status,
        subject=record.subject,
        body_text=record.body_text,
        flags=list(record.flags),
        confidence=record.confidence,
        citations=[item.model_dump(mode="json") for item in record.citations],
        proposed_actions=[item.model_dump(mode="json") for item in record.proposed_actions],
        policy=dict(record.policy),
        created_at=created,
        sla_due_at=ensure_aware(ticket.sla_due_at)
        if ticket is not None and ticket.sla_due_at
        else None,
        stale=stale,
    )


def _received_at(raw: bytes, fallback: datetime) -> datetime:
    try:
        message = message_from_bytes(raw, policy=policy.default)
        value = str(message["Date"] or "")
        parsed = parsedate_to_datetime(value)
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            return fallback
        return parsed
    except (TypeError, ValueError):
        return fallback


class ClinicMailAgent:
    """Facade that owns one composed container; create it with :func:`create_agent`."""

    def __init__(self, container: Any, *, mailbox: MailboxPort | None = None) -> None:
        self._container = container
        self._mailbox = mailbox
        self._drafts: DraftService = container.draft_service

    # ------------------------------------------------------------------ factories
    @classmethod
    def from_settings(  # noqa: PLR0913 - the public factory mirrors the port injection points
        cls,
        settings: Any,
        *,
        llm: Any = None,
        embeddings: Any = None,
        mailbox: MailboxPort | None = None,
        sender: SenderPort | None = None,
        clock: Clock | None = None,
    ) -> ClinicMailAgent:
        """Compose the default adapters from ``AgentSettings``."""
        module = importlib.import_module("clinic_email_agent.adapters.container")
        container = module.build_container(
            settings,
            llm=llm,
            embeddings=embeddings,
            sender=sender,
            clock=clock,
        )
        return cls(container, mailbox=mailbox)

    # ------------------------------------------------------------------ public API
    def handle_email(self, email: bytes | InboundEmail, *, account_id: str = "sim") -> HandleResult:
        """Run the full pipeline for one email and return its outcome."""
        raw = email.to_bytes() if isinstance(email, InboundEmail) else bytes(email)
        received_at = (
            email.date if isinstance(email, InboundEmail) and email.date is not None else None
        ) or _received_at(raw, self._container.clock.now())
        result = self._container.runner.run(raw, account_id=account_id, received_at=received_at)
        events = agent_events(result.events, message_id=result.message_id)
        return HandleResult(
            run_id=result.run_id,
            message_id=result.message_id,
            ticket=result.ticket,
            outcome=result.outcome,
            draft_id=result.draft_id,
            interrupted=result.interrupted,
            subject=result.subject,
            from_addr=result.from_addr,
            category=result.category,
            intent=result.intent,
            language=result.language,
            confidence=result.confidence,
            flags=result.flags,
            sla_due_at=result.sla_due_at,
            events=events,
        )

    def stream_email(
        self, email: bytes | InboundEmail, *, account_id: str = "sim"
    ) -> Iterator[AgentEvent]:
        """Yield the typed events recorded while processing one email."""
        yield from self.handle_email(email, account_id=account_id).events

    def list_drafts(self, status: DraftStatus | None = None) -> list[DraftView]:
        """Return queued drafts, newest first, optionally filtered by status."""
        now = self._container.clock.now()
        views = [
            _draft_view(
                record,
                now=now,
                ticket=(
                    self._container.tickets.get(record.ticket_id) if record.ticket_id else None
                ),
            )
            for record in self._container.drafts.list(status=status, limit=500)
        ]
        views.sort(
            key=lambda view: (
                view.sla_due_at is None,
                view.sla_due_at or view.created_at,
                view.created_at,
            )
        )
        return views

    def get_draft(self, draft_id: str) -> DraftView:
        """Return one draft or raise ``KeyError`` when it does not exist."""
        record = self._container.drafts.get(draft_id)
        if record is None:
            raise KeyError(draft_id)
        ticket = self._container.tickets.get(record.ticket_id) if record.ticket_id else None
        return _draft_view(record, now=self._container.clock.now(), ticket=ticket)

    def approve_draft(
        self, draft_id: str, operator: str, body_text: str | None = None
    ) -> DraftView:
        """Approve (optionally editing first) and send a pending draft."""
        self._drafts.approve(
            draft_id,
            user=operator,
            body_text=body_text,
            acknowledged_flags=True,
        )
        return self.get_draft(draft_id)

    def reject_draft(
        self, draft_id: str, operator: str, reason: str, handoff: bool = False
    ) -> DraftView:
        """Reject a pending draft with a mandatory reason."""
        self._drafts.reject(draft_id, user=operator, reason=reason, handoff=handoff)
        return self.get_draft(draft_id)

    def process_directory(self, path: str | Path) -> list[HandleResult]:
        """Process every ``*.eml`` file in ``path`` sorted by filename."""
        directory = Path(path)
        results: list[HandleResult] = []
        for file in sorted(directory.glob("*.eml")):
            results.append(self.handle_email(file.read_bytes()))
        return results

    def verify_audit(self) -> ChainStatus:
        """Verify the append-only hash chain."""
        return cast(ChainStatus, self._container.audit.verify())

    def close(self) -> None:
        """Release the SQLite engine and the checkpointer."""
        self._container.close()

    @property
    def container(self) -> Any:
        """Internal container (not part of the public SDK contract)."""
        return self._container


def create_agent(settings: Any = None, **kwargs: Any) -> ClinicMailAgent:
    """Build an agent from settings (or the default settings) and optional ports."""
    if settings is None:
        config = importlib.import_module("clinic_email_agent.adapters.config")
        settings = config.AgentSettings()
    return ClinicMailAgent.from_settings(settings, **kwargs)


__all__ = [
    "AttachmentInput",
    "ClinicMailAgent",
    "DraftView",
    "HandleResult",
    "InboundEmail",
    "create_agent",
]
