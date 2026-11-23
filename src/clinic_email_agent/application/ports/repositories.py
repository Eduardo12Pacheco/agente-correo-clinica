"""Repository ports and the records they exchange (T7, S6/S16/S31/S39).

The Protocols are the only persistence surface the application is allowed to
see; SQLAlchemy stays inside ``adapters/persistence``.  Records are frozen
pydantic models so they round-trip through JSON state and traces.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field

from clinic_email_agent.domain.enums import (
    ActionKind,
    DataClass,
    DraftStatus,
    Priority,
    RiskFlag,
    Role,
    SlaState,
    ThreadStatus,
    TicketKind,
)


class Record(BaseModel):
    """Immutable repository record."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class PatientRecord(Record):
    id: str
    full_name: str
    cedula: str
    birth_date: date
    sex: str
    phone: str
    email: str
    preferred_branch: str | None = None
    insurer: str | None = None
    guardian_name: str | None = None
    guardian_cedula: str | None = None
    guardian_phone: str | None = None
    consent_lopdp_at: datetime | None = None
    erased_at: datetime | None = None


class ClinicalRecord(Record):
    patient_id: str
    allergies: str = ""
    treatment_plan: str = ""
    notes: str = ""
    last_diagnosis: str = ""


class AppointmentRecord(Record):
    id: str
    patient_id: str
    practitioner_id: str
    service_code: str
    branch: str
    starts_at: datetime
    ends_at: datetime
    status: str


class ThreadRecord(Record):
    id: str
    subject_norm: str = ""
    status: ThreadStatus = ThreadStatus.BOT
    owner_user_id: str | None = None
    patient_id: str | None = None
    participants: list[str] = Field(default_factory=list)
    last_message_at: datetime
    created_at: datetime
    verification_attempts: int = 0
    locked_until: datetime | None = None


class MessageRecord(Record):
    id: str
    account_id: str
    folder: str
    uid: int
    direction: str
    kind: str = "in"
    message_id_header: str | None = None
    in_reply_to: str | None = None
    references: list[str] = Field(default_factory=list)
    from_addr: str
    to: list[str] = Field(default_factory=list)
    cc: list[str] = Field(default_factory=list)
    subject: str = ""
    date: datetime
    received_at: datetime
    raw_sha256: str = ""
    size: int = 0
    flags: list[str] = Field(default_factory=list)
    thread_id: str | None = None
    ticket_id: str | None = None
    category: str | None = None
    status: str = "received"
    attempts: int = 0
    error: str | None = None
    draft_id: str | None = None


class TicketRecord(Record):
    id: str
    number: str
    thread_id: str | None = None
    kind: TicketKind = TicketKind.GENERAL
    priority: Priority = Priority.NORMAL
    status: str = "open"
    sla_due_at: datetime | None = None
    sla_state: SlaState = SlaState.ON_TIME
    first_response_at: datetime | None = None
    created_at: datetime
    assignee_id: str | None = None


class CitationRecord(Record):
    n: int
    title: str
    doc_id: str
    chunk_id: str
    version: int = 1
    snippet: str = ""


class ProposedActionRecord(Record):
    kind: ActionKind
    args: dict[str, Any] = Field(default_factory=dict)
    human_text: str
    risk: str
    idempotency_key: str


class DraftRecord(Record):
    id: str
    thread_id: str
    ticket_id: str | None = None
    message_id: str
    status: DraftStatus = DraftStatus.PENDING
    subject: str = ""
    body_text: str = ""
    citations: list[CitationRecord] = Field(default_factory=list)
    proposed_actions: list[ProposedActionRecord] = Field(default_factory=list)
    policy: dict[str, Any] = Field(default_factory=dict)
    flags: list[RiskFlag] = Field(default_factory=list)
    confidence: float = 0.0
    created_at: datetime
    decided_at: datetime | None = None
    decided_by: str | None = None
    graph_thread_id: str | None = None
    action_results: list[dict[str, Any]] = Field(default_factory=list)


class DraftRevisionRecord(Record):
    id: str
    draft_id: str
    rev: int
    author_kind: str
    user_id: str | None = None
    body_text: str = ""
    subject: str = ""
    diff: dict[str, Any] = Field(default_factory=dict)
    diff_stats: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class AnalysisRecord(Record):
    id: str
    message_id: str
    language: str
    category: str
    intent: str
    intent_confidence: float = 0.0
    intent_source: str = "rule"
    risk_flags: list[RiskFlag] = Field(default_factory=list)
    security: dict[str, Any] = Field(default_factory=dict)
    entities: dict[str, Any] = Field(default_factory=dict)
    identity: dict[str, Any] = Field(default_factory=dict)
    policy: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class AccountRecord(Record):
    id: str
    name: str
    kind: str = "simulator"
    imap_host: str | None = None
    imap_port: int | None = None
    imap_security: str | None = None
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_security: str | None = None
    username: str | None = None
    auth_mode: str = "password"
    verify_certs: bool = True
    folders: dict[str, str] = Field(default_factory=dict)
    enabled: bool = True
    auto_send_enabled: bool = False


class SyncStateRecord(Record):
    account_id: str
    folder: str
    uidvalidity: int = 1
    last_uid: int = 0
    updated_at: datetime


class TraceRecord(Record):
    id: str
    run_id: str
    message_id: str | None = None
    ticket_id: str | None = None
    status: str = "running"
    started_at: datetime
    finished_at: datetime | None = None
    tokens_in: int = 0
    tokens_out: int = 0
    model: str = ""
    outcome: str | None = None


class TraceSpanRecord(Record):
    id: str
    trace_id: str
    seq: int
    node: str
    started_at: datetime
    duration_ms: int = 0
    status: str = "ok"
    detail: dict[str, Any] = Field(default_factory=dict)


class AutoSendLogRecord(Record):
    id: str
    ts: datetime
    recipient_hash: str
    kind: str
    ticket_id: str | None = None


class EvalRunRecord(Record):
    id: str
    started_at: datetime
    model: str
    provider: str
    summary: dict[str, Any] = Field(default_factory=dict)


class EvalResultRecord(Record):
    run_id: str
    scenario_id: str
    passed: bool
    detail: dict[str, Any] = Field(default_factory=dict)
    latency_ms: int = 0


class UserRecord(Record):
    id: str
    username: str
    password_hash: str
    role: Role
    disabled: bool = False
    created_at: datetime


class PatientRepo(Protocol):
    def save(self, patient: PatientRecord) -> None: ...
    def all(self) -> list[PatientRecord]: ...
    def by_id(self, patient_id: str) -> PatientRecord | None: ...
    def by_cedula(self, cedula: str) -> PatientRecord | None: ...
    def by_email(self, email: str) -> PatientRecord | None: ...
    def minors_by_guardian_cedula(self, cedula: str) -> list[PatientRecord]: ...
    def search(self, query: str, *, limit: int = 50) -> list[PatientRecord]: ...
    def clinical(self, patient_id: str) -> ClinicalRecord | None: ...
    def save_clinical(self, record: ClinicalRecord) -> None: ...
    def erase(self, patient_id: str, *, now: datetime) -> bool: ...


class AppointmentRepo(Protocol):
    def save(self, appointment: AppointmentRecord) -> None: ...
    def by_id(self, appointment_id: str) -> AppointmentRecord | None: ...
    def list_for_patient(self, patient_id: str) -> list[AppointmentRecord]: ...
    def busy_between(self, start: datetime, end: datetime) -> list[AppointmentRecord]: ...
    def set_status(self, appointment_id: str, status: str) -> None: ...


class ThreadRepo(Protocol):
    def get(self, thread_id: str) -> ThreadRecord | None: ...
    def create(self, thread: ThreadRecord) -> None: ...
    def set_status(
        self, thread_id: str, status: ThreadStatus, *, owner_user_id: str | None = None
    ) -> None: ...
    def touch(self, thread_id: str, *, last_message_at: datetime, participant: str) -> None: ...
    def set_patient(self, thread_id: str, patient_id: str | None) -> None: ...
    def increment_attempts(self, thread_id: str) -> int: ...
    def lock_until(self, thread_id: str, until: datetime) -> None: ...
    def list(
        self,
        *,
        status: ThreadStatus | None = None,
        cursor: datetime | None = None,
        limit: int = 50,
    ) -> list[ThreadRecord]: ...


class MessageRepo(Protocol):
    def add(self, message: MessageRecord) -> None: ...
    def by_id(self, message_id: str) -> MessageRecord | None: ...
    def by_message_id_header(self, value: str) -> MessageRecord | None: ...
    def list_for_thread(self, thread_id: str) -> list[MessageRecord]: ...
    def mark_status(
        self,
        message_id: str,
        status: str,
        *,
        error: str | None = None,
        attempts: int | None = None,
        draft_id: str | None = None,
    ) -> None: ...
    def link(
        self,
        message_id: str,
        *,
        thread_id: str | None = None,
        ticket_id: str | None = None,
        category: str | None = None,
    ) -> None: ...
    def move(self, message_id: str, folder: str) -> None: ...
    def by_raw_sha256(self, digest: str) -> MessageRecord | None: ...
    def by_uid(
        self, account_id: str, uid: int, *, folder: str | None = None
    ) -> MessageRecord | None: ...
    def list_folder(
        self,
        account_id: str,
        folder: str,
        *,
        since_uid: int | None = None,
        since: datetime | None = None,
        limit: int = 100,
    ) -> list[MessageRecord]: ...
    def set_flags(self, message_id: str, flags: list[str]) -> None: ...
    def set_location(self, message_id: str, *, folder: str, uid: int) -> None: ...
    def mark_attempt(self, message_id: str, *, error: str) -> int: ...
    def mark_processed(self, account_id: str, key: str) -> None: ...
    def is_processed(self, account_id: str, key: str) -> bool: ...
    def anonymise_patient_mail(self, patient_id: str, *, replacement_email: str) -> list[str]: ...
    def raw_hashes_for_patient(self, patient_id: str) -> list[str]: ...
    def count_for_patient(self, patient_id: str) -> int: ...


class TicketRepo(Protocol):
    def allocate_number(self, year: int) -> int: ...
    def create(self, ticket: TicketRecord) -> None: ...
    def by_number(self, number: str) -> TicketRecord | None: ...
    def get(self, ticket_id: str) -> TicketRecord | None: ...
    def set_sla(self, ticket_id: str, due_at: datetime, state: SlaState) -> None: ...
    def mark_first_response(self, ticket_id: str, at: datetime) -> None: ...
    def list_open(self) -> list[TicketRecord]: ...
    def open_for_thread(self, thread_id: str) -> TicketRecord | None: ...
    def reopen(self, ticket_id: str) -> None: ...
    def set_classification(
        self, ticket_id: str, *, kind: TicketKind, priority: Priority
    ) -> None: ...


class DraftRepo(Protocol):
    def create(self, draft: DraftRecord) -> None: ...
    def get(self, draft_id: str) -> DraftRecord | None: ...
    def set_status(
        self,
        draft_id: str,
        status: DraftStatus,
        *,
        decided_by: str | None = None,
        decided_at: datetime | None = None,
    ) -> None: ...
    def add_revision(self, revision: DraftRevisionRecord) -> None: ...
    def revisions(self, draft_id: str) -> list[DraftRevisionRecord]: ...
    def next_revision(self, draft_id: str) -> int: ...
    def set_content(self, draft_id: str, *, subject: str, body_text: str) -> None: ...
    def set_action_results(self, draft_id: str, results: list[dict[str, Any]]) -> None: ...
    def supersede_older(self, thread_id: str, keep_id: str) -> int: ...
    def list(
        self,
        *,
        status: DraftStatus | None = None,
        flag: RiskFlag | None = None,
        cursor: datetime | None = None,
        limit: int = 50,
    ) -> list[DraftRecord]: ...
    def by_graph_thread_id(self, graph_thread_id: str) -> DraftRecord | None: ...
    def set_graph_thread_id(self, draft_id: str, graph_thread_id: str) -> None: ...


class AnalysisRepo(Protocol):
    def create(self, analysis: AnalysisRecord) -> None: ...
    def by_message_id(self, message_id: str) -> AnalysisRecord | None: ...


class AccountRepo(Protocol):
    def list(self) -> list[AccountRecord]: ...
    def get(self, account_id: str) -> AccountRecord | None: ...
    def upsert(self, account: AccountRecord) -> None: ...
    def delete(self, account_id: str) -> bool: ...
    def get_sync_state(self, account_id: str, folder: str) -> SyncStateRecord | None: ...
    def set_sync_state(self, state: SyncStateRecord) -> None: ...


class SettingsRepo(Protocol):
    def get(self, key: str) -> Any | None: ...
    def set(self, key: str, value: Any, *, updated_by: str | None = None) -> None: ...
    def all(self) -> dict[str, Any]: ...


class UserRepo(Protocol):
    def by_username(self, username: str) -> UserRecord | None: ...
    def create(self, user: UserRecord) -> None: ...
    def count(self) -> int: ...
    def list(self) -> list[UserRecord]: ...


class TraceRepo(Protocol):
    def start(self, trace: TraceRecord) -> None: ...
    def finish(  # noqa: PLR0913 - explicit repository API
        self,
        trace_id: str,
        *,
        status: str,
        finished_at: datetime,
        outcome: str | None = None,
        tokens_in: int | None = None,
        tokens_out: int | None = None,
        message_id: str | None = None,
        ticket_id: str | None = None,
    ) -> None: ...
    def add_span(self, span: TraceSpanRecord) -> None: ...
    def get(self, trace_id: str) -> TraceRecord | None: ...
    def by_run_id(self, run_id: str) -> TraceRecord | None: ...
    def list_traces(self, *, limit: int = 50) -> list[TraceRecord]: ...
    def spans(self, trace_id: str) -> list[TraceSpanRecord]: ...


class AutoSendLogRepo(Protocol):
    def add(self, entry: AutoSendLogRecord) -> None: ...
    def count_since(self, recipient_hash: str, kind: str, since: datetime) -> int: ...
    def count_since_any(self, kind: str, since: datetime) -> int: ...
    def has_for_ticket(self, ticket_id: str, kind: str) -> bool: ...


class EvalRepo(Protocol):
    def create_run(self, run: EvalRunRecord) -> None: ...
    def finish_run(self, run_id: str, summary: dict[str, Any]) -> None: ...
    def add_result(self, result: EvalResultRecord) -> None: ...
    def list_runs(self, *, limit: int = 20) -> list[EvalRunRecord]: ...
    def get_run(self, run_id: str) -> EvalRunRecord | None: ...
    def results(self, run_id: str) -> list[EvalResultRecord]: ...


__all__ = [
    "AccountRecord",
    "AccountRepo",
    "AnalysisRecord",
    "AnalysisRepo",
    "AppointmentRecord",
    "AppointmentRepo",
    "AutoSendLogRecord",
    "AutoSendLogRepo",
    "CitationRecord",
    "ClinicalRecord",
    "DataClass",
    "DraftRecord",
    "DraftRepo",
    "DraftRevisionRecord",
    "EvalRepo",
    "EvalResultRecord",
    "EvalRunRecord",
    "MessageRecord",
    "MessageRepo",
    "PatientRecord",
    "PatientRepo",
    "ProposedActionRecord",
    "SettingsRepo",
    "SyncStateRecord",
    "ThreadRecord",
    "ThreadRepo",
    "TicketRecord",
    "TicketRepo",
    "TraceRecord",
    "TraceRepo",
    "TraceSpanRecord",
    "UserRecord",
    "UserRepo",
]
