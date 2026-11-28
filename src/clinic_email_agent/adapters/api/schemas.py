"""Pydantic response/request models of the REST API (D35, S51).

Fields that carry patient data are tagged with the classification of CLINIC.md
section 4 so the API contract is auditable, not just the database.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ApiModel(BaseModel):
    """Base API model: no unknown output fields."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)


def _cls(level: str) -> dict[str, Any]:
    return {"cls": level}


# --------------------------------------------------------------------- auth
class LoginRequest(ApiModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class LoginResponse(ApiModel):
    username: str
    role: str
    csrf_token: str


class MeResponse(ApiModel):
    username: str
    role: str
    csrf_token: str


# ------------------------------------------------------------------- status
class ModelPill(ApiModel):
    ok: bool
    provider: str
    model: str
    detail: str


class MailboxStatusOut(ApiModel):
    account_id: str
    connected: bool
    mode: str
    last_ok_at: datetime | None = None
    last_error: str | None = None


class CountersOut(ApiModel):
    pending_drafts: int = 0
    at_risk: int = 0
    breached: int = 0


class StatusOut(ApiModel):
    model: ModelPill
    mailbox: MailboxStatusOut
    counters: CountersOut
    demo: bool
    clock: datetime
    version: str


# ------------------------------------------------------------------ tickets
class TicketOut(ApiModel):
    id: str
    number: str
    kind: str
    priority: str
    status: str
    sla_due_at: datetime | None = None
    sla_state: str
    first_response_at: datetime | None = None


# ------------------------------------------------------------------ threads
class BannerOut(ApiModel):
    kind: Literal["phishing", "injection", "auto_reply", "quarantine"]
    text: str


class AttachmentOut(ApiModel):
    filename: str
    content_type: str
    size: int
    kind: str
    note: str | None = None
    flags: list[str] = Field(default_factory=list)


class HiddenSpanOut(ApiModel):
    """Hidden/injected span neutralised by the detector (T30)."""

    kind: str
    text: str = Field(json_schema_extra=_cls("P2"))
    technique: str
    offset: int | None = Field(default=None, ge=0)


class ThreadSummary(ApiModel):
    id: str
    subject: str
    from_addr: str = Field(json_schema_extra=_cls("P1"))
    from_name: str | None = Field(default=None, json_schema_extra=_cls("P1"))
    preview: str = ""
    last_message_at: datetime
    status: str
    folder: str
    ticket: str | None = None
    sla_due_at: datetime | None = None
    sla_state: str | None = None
    intent: str | None = None
    category: str | None = None
    flags: list[str] = Field(default_factory=list)
    risk_level: str = "low"
    patient_id: str | None = None
    unread: bool = False


class ThreadMessageOut(ApiModel):
    id: str
    direction: str
    kind: str
    message_id_header: str | None = None
    in_reply_to: str | None = None
    from_addr: str = Field(json_schema_extra=_cls("P1"))
    from_name: str | None = Field(default=None, json_schema_extra=_cls("P1"))
    to: list[str] = Field(default_factory=list, json_schema_extra=_cls("P1"))
    cc: list[str] = Field(default_factory=list, json_schema_extra=_cls("P1"))
    subject: str = Field(json_schema_extra=_cls("P1"))
    date: datetime
    body_new: str = Field(json_schema_extra=_cls("P2"))
    quoted_text: str = Field(default="", json_schema_extra=_cls("P2"))
    attachments: list[AttachmentOut] = Field(default_factory=list)
    banners: list[BannerOut] = Field(default_factory=list)
    hidden_spans: list[HiddenSpanOut] = Field(default_factory=list)
    injection_audit_seq: int | None = None
    status: str
    category: str | None = None


class ThreadEventOut(ApiModel):
    seq: int
    ts: datetime
    actor: str
    event: str
    payload: dict[str, Any] = Field(default_factory=dict)


class ThreadDetail(ApiModel):
    thread: ThreadSummary
    messages: list[ThreadMessageOut]
    analysis: dict[str, Any] | None = None
    ticket: TicketOut | None = None
    events: list[ThreadEventOut] = Field(default_factory=list)
    run_id: str | None = None
    trace_id: str | None = None


class ThreadList(ApiModel):
    items: list[ThreadSummary]
    next_cursor: str | None = None


class ThreadMoveRequest(ApiModel):
    folder: str = Field(min_length=1, max_length=40)


# ------------------------------------------------------------------- drafts
class ProposedActionOut(ApiModel):
    kind: str
    args: dict[str, Any] = Field(default_factory=dict)
    human_text: str
    risk: str
    idempotency_key: str


class CitationOut(ApiModel):
    n: int
    title: str
    doc_id: str
    chunk_id: str
    version: int = 1
    snippet: str = ""


class RevisionOut(ApiModel):
    id: str
    rev: int
    author_kind: str
    user_id: str | None = None
    body_text: str = Field(json_schema_extra=_cls("P2"))
    subject: str = Field(json_schema_extra=_cls("P1"))
    diff: dict[str, Any] = Field(default_factory=dict)
    diff_stats: dict[str, int] = Field(default_factory=dict)
    created_at: datetime


class DraftSummary(ApiModel):
    id: str
    thread_id: str
    message_id: str
    ticket: str | None = None
    subject: str = Field(json_schema_extra=_cls("P1"))
    from_addr: str = Field(default="", json_schema_extra=_cls("P1"))
    to: list[str] = Field(default_factory=list, json_schema_extra=_cls("P1"))
    intent: str | None = None
    status: str
    flags: list[str] = Field(default_factory=list)
    flag_labels: list[str] = Field(default_factory=list)
    confidence: float = 0.0
    proposed_actions_count: int = 0
    created_at: datetime
    sla_due_at: datetime | None = None
    sla_state: str | None = None
    risk_level: str = "low"
    stale: bool = False
    revision_count: int = 0


class DraftList(ApiModel):
    items: list[DraftSummary]
    next_cursor: str | None = None


class DraftMessageOut(ApiModel):
    id: str
    thread_id: str | None = None
    from_addr: str = Field(json_schema_extra=_cls("P1"))
    to: list[str] = Field(default_factory=list, json_schema_extra=_cls("P1"))
    cc: list[str] = Field(default_factory=list, json_schema_extra=_cls("P1"))
    subject: str = Field(json_schema_extra=_cls("P1"))
    date: datetime
    body_text: str = Field(json_schema_extra=_cls("P2"))
    quoted_text: str = Field(default="", json_schema_extra=_cls("P2"))
    attachments: list[AttachmentOut] = Field(default_factory=list)


class DraftDetail(ApiModel):
    id: str
    thread_id: str
    message_id: str
    ticket: str | None = None
    patient_id: str | None = None
    status: str
    subject: str = Field(json_schema_extra=_cls("P1"))
    body_text: str = Field(json_schema_extra=_cls("P2"))
    recipients: list[str] = Field(default_factory=list, json_schema_extra=_cls("P1"))
    cc: list[str] = Field(default_factory=list, json_schema_extra=_cls("P1"))
    in_reply_to: str | None = None
    references: list[str] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)
    flag_labels: list[str] = Field(default_factory=list)
    confidence: float = 0.0
    policy: dict[str, Any] = Field(default_factory=dict)
    citations: list[CitationOut] = Field(default_factory=list)
    proposed_actions: list[ProposedActionOut] = Field(default_factory=list)
    revisions: list[RevisionOut] = Field(default_factory=list)
    message: DraftMessageOut | None = None
    analysis: dict[str, Any] | None = None
    diff: dict[str, Any] = Field(default_factory=dict)
    sla_due_at: datetime | None = None
    sla_state: str | None = None
    risk_level: str = "low"
    stale: bool = False
    can_approve: bool = True
    run_id: str | None = None
    trace_id: str | None = None


class DraftUpdateRequest(ApiModel):
    body_text: str = Field(min_length=1)
    subject: str | None = Field(default=None, max_length=300)


class DraftUpdateResponse(ApiModel):
    revision: int
    diff: dict[str, Any]
    stats: dict[str, int]
    warnings: list[str] = Field(default_factory=list)


class DraftApproveRequest(ApiModel):
    body_text: str | None = None
    subject: str | None = Field(default=None, max_length=300)
    acknowledged_flags: bool = False


class DraftRejectRequest(ApiModel):
    reason: str = Field(min_length=1, max_length=1000)
    handoff: bool = True


# ----------------------------------------------------------------- patients
class AppointmentOut(ApiModel):
    id: str
    patient_id: str
    practitioner_id: str
    service_code: str
    branch: str
    starts_at: datetime
    ends_at: datetime
    status: str


class PatientSummary(ApiModel):
    id: str
    full_name: str = Field(json_schema_extra=_cls("P1"))
    phone: str = Field(json_schema_extra=_cls("P1"))
    email: str = Field(json_schema_extra=_cls("P1"))
    preferred_branch: str | None = Field(default=None, json_schema_extra=_cls("P1"))
    insurer: str | None = Field(default=None, json_schema_extra=_cls("P1"))
    is_minor: bool = False
    next_appointment: AppointmentOut | None = None
    erased_at: datetime | None = None


class PatientList(ApiModel):
    items: list[PatientSummary]


class PatientDetail(PatientSummary):
    cedula: str = Field(json_schema_extra=_cls("P1"))
    sex: str = Field(json_schema_extra=_cls("P1"))
    birth_date: str = Field(json_schema_extra=_cls("P1"))
    consent_lopdp_at: datetime | None = Field(default=None, json_schema_extra=_cls("P1"))
    guardian_name: str | None = Field(default=None, json_schema_extra=_cls("P1"))
    appointments: list[AppointmentOut] = Field(default_factory=list)
    mails_count: int = 0
    clinical_available: bool = False


class ClinicalView(ApiModel):
    patient_id: str
    classification: Literal["P3"] = "P3"
    allergies: str
    treatment_plan: str
    notes: str
    last_diagnosis: str
    lock_banner: str = (
        "Información clínica restringida: solo el rol clínico y nunca por canales de paciente."
    )


# ---------------------------------------------------------------- simulator
class SimulatorEmailRequest(ApiModel):
    from_: str = Field(alias="from", min_length=3, max_length=320)
    to: str | None = None
    subject: str = Field(min_length=1, max_length=300)
    body: str = ""
    in_reply_to: str | None = None
    references: list[str] = Field(default_factory=list)
    attachment_sample: Literal["none", "pdf", "image"] = "none"

    model_config = ConfigDict(extra="forbid", populate_by_name=True, from_attributes=True)


class SimulatorAccepted(ApiModel):
    message_id: str
    run_id: str


class SimulatorMessageOut(ApiModel):
    id: str
    direction: str
    kind: str
    folder: str
    uid: int
    from_addr: str = Field(json_schema_extra=_cls("P1"))
    from_name: str | None = Field(default=None, json_schema_extra=_cls("P1"))
    to: list[str] = Field(default_factory=list, json_schema_extra=_cls("P1"))
    subject: str = Field(json_schema_extra=_cls("P1"))
    date: datetime
    body_text: str = Field(json_schema_extra=_cls("P2"))
    message_id_header: str | None = None
    in_reply_to: str | None = None
    thread_id: str | None = None
    status: str
    attachments: list[AttachmentOut] = Field(default_factory=list)


class SimulatorMailboxOut(ApiModel):
    address: str
    folder: str
    items: list[SimulatorMessageOut]


class ScenarioOut(ApiModel):
    id: str
    title: str
    category: str
    intent: str | None = None
    language: str
    outcome: str
    adversarial: bool = False


class ScenarioList(ApiModel):
    items: list[ScenarioOut]


# ------------------------------------------------------------ mail accounts
class AccountOut(ApiModel):
    id: str
    name: str
    kind: str
    imap_host: str | None = None
    imap_port: int | None = None
    imap_security: str | None = None
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_security: str | None = None
    username: str | None = Field(default=None, json_schema_extra=_cls("P4"))
    auth_mode: str = "password"
    verify_certs: bool = True
    folders: dict[str, str] = Field(default_factory=dict)
    enabled: bool = True
    auto_send_enabled: bool = False


class AccountList(ApiModel):
    items: list[AccountOut]


class AccountUpdate(ApiModel):
    name: str | None = Field(default=None, max_length=120)
    enabled: bool | None = None
    auto_send_enabled: bool | None = None
    imap_host: str | None = None
    imap_port: int | None = Field(default=None, ge=1, le=65535)
    imap_security: Literal["ssl", "starttls", "none"] | None = None
    smtp_host: str | None = None
    smtp_port: int | None = Field(default=None, ge=1, le=65535)
    smtp_security: Literal["ssl", "starttls", "none"] | None = None
    username: str | None = None
    auth_mode: Literal["password", "xoauth2"] | None = None
    verify_certs: bool | None = None


class SecretRequest(ApiModel):
    secret: str = Field(min_length=1, max_length=512)


class AccountTestOut(ApiModel):
    ok: bool
    mode: str
    detail: str
    capabilities: dict[str, bool] = Field(default_factory=dict)
    sender: bool = False


# ----------------------------------------------------------------- settings
class SettingsOut(ApiModel):
    autosend_enabled: bool = True
    autosend_threshold: float = 0.85
    ack_enabled: bool = True
    poll_interval_s: int = 60
    sla_first_response_minutes: int = 120
    sla_emergency_minutes: int = 15
    autosend_per_sender_24h: int = 3
    autosend_per_hour: int = 30


class SettingsUpdate(ApiModel):
    autosend_enabled: bool | None = None
    autosend_threshold: float | None = Field(default=None, ge=0.5, le=1.0)
    ack_enabled: bool | None = None
    poll_interval_s: int | None = Field(default=None, ge=1)
    sla_first_response_minutes: int | None = Field(default=None, ge=15)
    sla_emergency_minutes: int | None = Field(default=None, ge=1)
    autosend_per_sender_24h: int | None = Field(default=None, ge=1)
    autosend_per_hour: int | None = Field(default=None, ge=1)


# ------------------------------------------------------------------- policy
class PolicyRuleOut(ApiModel):
    id: str
    outcome: str
    title: str


class ToolPolicyOut(ApiModel):
    name: str
    risk: str
    approval: str
    deferred: bool = False


class PolicyOut(ApiModel):
    rules: list[PolicyRuleOut]
    tools: list[ToolPolicyOut]
    classification: dict[str, str]
    autosend: dict[str, Any]


# -------------------------------------------------------------------- audit
class AuditEventOut(ApiModel):
    seq: int
    ts: datetime
    actor: str
    event: str
    subject_type: str
    subject_id: str
    hash: str
    prev_hash: str
    payload: dict[str, Any] = Field(default_factory=dict)


class ChainSummaryOut(ApiModel):
    intact: bool
    events: int
    first_bad_seq: int | None = None


class AuditList(ApiModel):
    items: list[AuditEventOut]
    chain: ChainSummaryOut
    next_cursor: str | None = None


class ChainStatusOut(ApiModel):
    ok: bool
    events: int
    broken_at: int | None = None
    detail: str = ""


# ------------------------------------------------------------------- traces
class TraceOut(ApiModel):
    id: str
    run_id: str
    message_id: str | None = None
    ticket_id: str | None = None
    ticket_number: str | None = None
    intent: str | None = None
    duration_ms: int | None = None
    status: str
    started_at: datetime
    finished_at: datetime | None = None
    tokens_in: int = 0
    tokens_out: int = 0
    model: str = ""
    outcome: str | None = None


class TraceSpanOut(ApiModel):
    id: str
    seq: int
    node: str
    started_at: datetime
    duration_ms: int
    status: str
    detail: dict[str, Any] = Field(default_factory=dict)


class TraceList(ApiModel):
    items: list[TraceOut]


class TraceDetail(ApiModel):
    trace: TraceOut
    spans: list[TraceSpanOut]


# --------------------------------------------------------------------- eval
class EvalRunOut(ApiModel):
    id: str
    started_at: datetime
    model: str
    provider: str
    summary: dict[str, Any] = Field(default_factory=dict)


class EvalRunList(ApiModel):
    items: list[EvalRunOut]


class EvalResultOut(ApiModel):
    scenario_id: str
    passed: bool
    detail: dict[str, Any] = Field(default_factory=dict)
    latency_ms: int = 0


class EvalRunDetail(ApiModel):
    run: EvalRunOut
    results: list[EvalResultOut]


# ----------------------------------------------------------------------- kb
class KbDocumentOut(ApiModel):
    id: str
    title: str
    version: int
    updated: str
    classification: str
    chunks: int


class KbDocumentList(ApiModel):
    items: list[KbDocumentOut]


class RetrievedOut(ApiModel):
    chunk_id: str
    doc_id: str
    title: str
    version: int
    heading: str
    text: str
    scope: str
    scores: dict[str, float] = Field(default_factory=dict)
    norm_rrf: float = 0.0


class RetrievedList(ApiModel):
    items: list[RetrievedOut]
    degraded: bool = False


# ---------------------------------------------------------------- misc
class SlaSummaryOut(ApiModel):
    on_time: int = 0
    at_risk: int = 0
    breached: int = 0


class EraseOut(ApiModel):
    patient_id: str
    messages_anonymised: int
    raw_files_deleted: int


class HealthOut(ApiModel):
    status: Literal["ok"] = "ok"
    version: str


class ReadyOut(ApiModel):
    db: str
    migrations: str
    kb_index: str
    vector_index: str
    model: str


__all__ = [
    name
    for name in dir()
    if name.endswith(("Out", "Request", "Response", "Detail", "List", "Update"))
]
