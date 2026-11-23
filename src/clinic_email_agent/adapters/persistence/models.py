"""SQLAlchemy 2.1 ORM models for the clinic SQLite store (D37, S31).

Every column carries ``info={"classification": "Pn"}`` so the architecture test
can prove that no persisted field escaped the P0-P4 taxonomy.  Datetimes are
stored as ISO-8601 text with the clinic offset so values read back are always
timezone-aware (SQLite's native ``DATETIME`` would drop the offset).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def _classification(level: str) -> dict[str, str]:
    return {"classification": level}


def _now() -> datetime:
    return datetime.now(UTC).astimezone()


class AwareDateTime(TypeDecorator[datetime]):
    """Persist aware datetimes as ISO-8601 text and restore the offset."""

    impl = String(40)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> str | None:
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("database datetimes must be timezone-aware")
        return value.isoformat(timespec="microseconds")

    def process_result_value(self, value: str | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("stored datetime lost its timezone")
        return parsed


class Base(DeclarativeBase):
    """Declarative base with deterministic constraint names."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class UserRow(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, info=_classification("P0"))
    username: Mapped[str] = mapped_column(
        String(120), nullable=False, unique=True, index=True, info=_classification("P0")
    )
    password_hash: Mapped[str] = mapped_column(
        String(255), nullable=False, info=_classification("P4")
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False, info=_classification("P0"))
    disabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, info=_classification("P0")
    )
    created_at: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, default=_now, info=_classification("P0")
    )

    __table_args__ = (CheckConstraint("role IN ('recepcion','clinician','admin')", name="role"),)


class SessionRow(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, info=_classification("P0"))
    token_hash: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True, info=_classification("P4")
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, info=_classification("P0")
    )
    csrf_token: Mapped[str] = mapped_column(String(64), nullable=False, info=_classification("P4"))
    created_at: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, default=_now, info=_classification("P0")
    )
    expires_at: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, info=_classification("P0")
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, default=_now, info=_classification("P0")
    )


class BranchRow(Base):
    __tablename__ = "branches"

    code: Mapped[str] = mapped_column(String(8), primary_key=True, info=_classification("P0"))
    name: Mapped[str] = mapped_column(String(120), nullable=False, info=_classification("P0"))
    address: Mapped[str] = mapped_column(String(255), nullable=False, info=_classification("P0"))


class PractitionerRow(Base):
    __tablename__ = "practitioners"

    id: Mapped[str] = mapped_column(String(8), primary_key=True, info=_classification("P0"))
    name: Mapped[str] = mapped_column(String(120), nullable=False, info=_classification("P0"))
    specialty: Mapped[str] = mapped_column(String(120), nullable=False, info=_classification("P0"))
    branches_json: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list, info=_classification("P0")
    )
    days_json: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list, info=_classification("P0")
    )


class ServiceRow(Base):
    __tablename__ = "services"

    code: Mapped[str] = mapped_column(String(8), primary_key=True, info=_classification("P0"))
    name: Mapped[str] = mapped_column(String(160), nullable=False, info=_classification("P0"))
    minutes: Mapped[int] = mapped_column(Integer, nullable=False, info=_classification("P0"))
    price_usd: Mapped[str] = mapped_column(String(16), nullable=False, info=_classification("P0"))
    practitioners_json: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list, info=_classification("P0")
    )
    notes: Mapped[str | None] = mapped_column(
        String(255), nullable=True, info=_classification("P0")
    )


class HolidayRow(Base):
    __tablename__ = "holidays"

    date: Mapped[date] = mapped_column(Date, primary_key=True, info=_classification("P0"))
    name: Mapped[str] = mapped_column(String(120), nullable=False, info=_classification("P0"))


class PatientRow(Base):
    __tablename__ = "patients"

    id: Mapped[str] = mapped_column(String(8), primary_key=True, info=_classification("P0"))
    full_name: Mapped[str] = mapped_column(String(160), nullable=False, info=_classification("P1"))
    cedula: Mapped[str] = mapped_column(
        String(10), nullable=False, unique=True, index=True, info=_classification("P1")
    )
    birth_date: Mapped[date] = mapped_column(Date, nullable=False, info=_classification("P1"))
    sex: Mapped[str] = mapped_column(String(16), nullable=False, info=_classification("P1"))
    phone: Mapped[str] = mapped_column(String(24), nullable=False, info=_classification("P1"))
    email: Mapped[str] = mapped_column(
        String(160), nullable=False, unique=True, index=True, info=_classification("P1")
    )
    preferred_branch: Mapped[str | None] = mapped_column(
        String(8), nullable=True, info=_classification("P1")
    )
    insurer: Mapped[str | None] = mapped_column(
        String(120), nullable=True, info=_classification("P1")
    )
    guardian_name: Mapped[str | None] = mapped_column(
        String(160), nullable=True, info=_classification("P1")
    )
    guardian_cedula: Mapped[str | None] = mapped_column(
        String(10), nullable=True, index=True, info=_classification("P1")
    )
    guardian_phone: Mapped[str | None] = mapped_column(
        String(24), nullable=True, info=_classification("P1")
    )
    consent_lopdp_at: Mapped[datetime | None] = mapped_column(
        AwareDateTime(), nullable=True, info=_classification("P1")
    )
    erased_at: Mapped[datetime | None] = mapped_column(
        AwareDateTime(), nullable=True, info=_classification("P0")
    )


class ClinicalRecordRow(Base):
    __tablename__ = "clinical_records"

    patient_id: Mapped[str] = mapped_column(
        ForeignKey("patients.id", ondelete="CASCADE"), primary_key=True, info=_classification("P0")
    )
    allergies: Mapped[str] = mapped_column(
        Text, nullable=False, default="", info=_classification("P3")
    )
    treatment_plan: Mapped[str] = mapped_column(
        Text, nullable=False, default="", info=_classification("P3")
    )
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="", info=_classification("P3"))
    last_diagnosis: Mapped[str] = mapped_column(
        Text, nullable=False, default="", info=_classification("P3")
    )


class AppointmentRow(Base):
    __tablename__ = "appointments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, info=_classification("P2"))
    patient_id: Mapped[str] = mapped_column(
        ForeignKey("patients.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        info=_classification("P2"),
    )
    practitioner_id: Mapped[str] = mapped_column(
        String(8), nullable=False, info=_classification("P2")
    )
    service_code: Mapped[str] = mapped_column(String(8), nullable=False, info=_classification("P2"))
    branch: Mapped[str] = mapped_column(String(8), nullable=False, info=_classification("P2"))
    starts_at: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, index=True, info=_classification("P2")
    )
    ends_at: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, info=_classification("P2")
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, info=_classification("P2"))

    __table_args__ = (
        CheckConstraint("status IN ('scheduled','completed','cancelled','no_show')", name="status"),
    )


class MailAccountRow(Base):
    __tablename__ = "mail_accounts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, info=_classification("P0"))
    name: Mapped[str] = mapped_column(String(120), nullable=False, info=_classification("P0"))
    kind: Mapped[str] = mapped_column(String(16), nullable=False, info=_classification("P0"))
    imap_host: Mapped[str | None] = mapped_column(
        String(255), nullable=True, info=_classification("P0")
    )
    imap_port: Mapped[int | None] = mapped_column(
        Integer, nullable=True, info=_classification("P0")
    )
    imap_security: Mapped[str | None] = mapped_column(
        String(16), nullable=True, info=_classification("P0")
    )
    smtp_host: Mapped[str | None] = mapped_column(
        String(255), nullable=True, info=_classification("P0")
    )
    smtp_port: Mapped[int | None] = mapped_column(
        Integer, nullable=True, info=_classification("P0")
    )
    smtp_security: Mapped[str | None] = mapped_column(
        String(16), nullable=True, info=_classification("P0")
    )
    username: Mapped[str | None] = mapped_column(
        String(255), nullable=True, info=_classification("P4")
    )
    auth_mode: Mapped[str] = mapped_column(
        String(16), nullable=False, default="password", info=_classification("P0")
    )
    verify_certs: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, info=_classification("P0")
    )
    folders_json: Mapped[dict[str, str]] = mapped_column(
        JSON, nullable=False, default=dict, info=_classification("P0")
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, info=_classification("P0")
    )
    auto_send_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, info=_classification("P0")
    )

    __table_args__ = (
        CheckConstraint("kind IN ('simulator','imap')", name="kind"),
        CheckConstraint("auth_mode IN ('password','xoauth2')", name="auth_mode"),
    )


class MailSyncStateRow(Base):
    __tablename__ = "mail_sync_state"

    account_id: Mapped[str] = mapped_column(
        ForeignKey("mail_accounts.id", ondelete="CASCADE"),
        primary_key=True,
        info=_classification("P0"),
    )
    folder: Mapped[str] = mapped_column(String(120), primary_key=True, info=_classification("P0"))
    uidvalidity: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, info=_classification("P0")
    )
    last_uid: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, info=_classification("P0")
    )
    updated_at: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, default=_now, info=_classification("P0")
    )


class MailMessageRow(Base):
    __tablename__ = "mail_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, info=_classification("P0"))
    account_id: Mapped[str] = mapped_column(
        ForeignKey("mail_accounts.id", ondelete="CASCADE"),
        nullable=False,
        info=_classification("P0"),
    )
    folder: Mapped[str] = mapped_column(String(120), nullable=False, info=_classification("P0"))
    uid: Mapped[int] = mapped_column(Integer, nullable=False, info=_classification("P0"))
    direction: Mapped[str] = mapped_column(String(8), nullable=False, info=_classification("P0"))
    kind: Mapped[str] = mapped_column(
        String(20), nullable=False, default="in", info=_classification("P0")
    )
    message_id_header: Mapped[str | None] = mapped_column(
        String(255), nullable=True, index=True, info=_classification("P1")
    )
    in_reply_to: Mapped[str | None] = mapped_column(
        String(255), nullable=True, info=_classification("P1")
    )
    references_json: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list, info=_classification("P1")
    )
    from_addr: Mapped[str] = mapped_column(String(255), nullable=False, info=_classification("P1"))
    to_json: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list, info=_classification("P1")
    )
    cc_json: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list, info=_classification("P1")
    )
    subject: Mapped[str] = mapped_column(
        Text, nullable=False, default="", info=_classification("P1")
    )
    date: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, info=_classification("P1")
    )
    received_at: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, info=_classification("P1")
    )
    raw_sha256: Mapped[str] = mapped_column(String(64), nullable=False, info=_classification("P0"))
    size: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, info=_classification("P0")
    )
    flags_json: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list, info=_classification("P0")
    )
    thread_id: Mapped[str | None] = mapped_column(
        ForeignKey("threads.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        info=_classification("P0"),
    )
    ticket_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, info=_classification("P0")
    )
    category: Mapped[str | None] = mapped_column(
        String(20), nullable=True, info=_classification("P0")
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="received", info=_classification("P0")
    )
    attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, info=_classification("P0")
    )
    error: Mapped[str | None] = mapped_column(Text, nullable=True, info=_classification("P0"))
    draft_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, info=_classification("P0")
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('received','processing','processed','failed','suppressed','quarantined')",
            name="status",
        ),
    )


class ThreadRow(Base):
    __tablename__ = "threads"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, info=_classification("P0"))
    subject_norm: Mapped[str] = mapped_column(
        Text, nullable=False, default="", info=_classification("P1")
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="bot", info=_classification("P0")
    )
    owner_user_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, info=_classification("P0")
    )
    patient_id: Mapped[str | None] = mapped_column(
        ForeignKey("patients.id", ondelete="SET NULL"), nullable=True, info=_classification("P0")
    )
    participants_json: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list, info=_classification("P1")
    )
    last_message_at: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, default=_now, index=True, info=_classification("P0")
    )
    created_at: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, default=_now, info=_classification("P0")
    )
    verification_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, info=_classification("P0")
    )
    locked_until: Mapped[datetime | None] = mapped_column(
        AwareDateTime(), nullable=True, info=_classification("P0")
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('bot','human','pending_approval','locked','closed')", name="status"
        ),
    )


class TicketRow(Base):
    __tablename__ = "tickets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, info=_classification("P0"))
    number: Mapped[str] = mapped_column(
        String(20), nullable=False, unique=True, index=True, info=_classification("P0")
    )
    thread_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, info=_classification("P0")
    )
    kind: Mapped[str] = mapped_column(
        String(16), nullable=False, default="general", info=_classification("P0")
    )
    priority: Mapped[str] = mapped_column(
        String(16), nullable=False, default="normal", info=_classification("P0")
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="open", info=_classification("P0")
    )
    sla_due_at: Mapped[datetime | None] = mapped_column(
        AwareDateTime(), nullable=True, index=True, info=_classification("P0")
    )
    sla_state: Mapped[str] = mapped_column(
        String(16), nullable=False, default="on_time", info=_classification("P0")
    )
    first_response_at: Mapped[datetime | None] = mapped_column(
        AwareDateTime(), nullable=True, info=_classification("P0")
    )
    created_at: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, default=_now, info=_classification("P0")
    )
    assignee_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, info=_classification("P0")
    )

    __table_args__ = (
        CheckConstraint("kind IN ('general','privacy','emergency','complaint')", name="kind"),
        CheckConstraint("priority IN ('normal','high','urgent')", name="priority"),
        CheckConstraint("status IN ('open','closed')", name="status"),
    )


class TicketSeqRow(Base):
    __tablename__ = "ticket_seq"

    year: Mapped[int] = mapped_column(Integer, primary_key=True, info=_classification("P0"))
    last: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, info=_classification("P0")
    )


class AnalysisRow(Base):
    __tablename__ = "analyses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, info=_classification("P1"))
    message_id: Mapped[str] = mapped_column(
        String(36), nullable=False, index=True, info=_classification("P1")
    )
    language: Mapped[str] = mapped_column(String(8), nullable=False, info=_classification("P1"))
    category: Mapped[str] = mapped_column(String(20), nullable=False, info=_classification("P1"))
    intent: Mapped[str] = mapped_column(String(32), nullable=False, info=_classification("P1"))
    intent_confidence: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, info=_classification("P1")
    )
    intent_source: Mapped[str] = mapped_column(
        String(16), nullable=False, info=_classification("P1")
    )
    risk_flags_json: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list, info=_classification("P1")
    )
    security_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict, info=_classification("P1")
    )
    entities_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict, info=_classification("P1")
    )
    identity_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict, info=_classification("P1")
    )
    policy_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict, info=_classification("P1")
    )
    created_at: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, default=_now, info=_classification("P1")
    )


class DraftRow(Base):
    __tablename__ = "drafts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, info=_classification("P0"))
    thread_id: Mapped[str] = mapped_column(String(36), nullable=False, info=_classification("P0"))
    ticket_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, info=_classification("P0")
    )
    message_id: Mapped[str] = mapped_column(String(36), nullable=False, info=_classification("P0"))
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending", info=_classification("P0")
    )
    subject: Mapped[str] = mapped_column(
        Text, nullable=False, default="", info=_classification("P1")
    )
    body_text: Mapped[str] = mapped_column(
        Text, nullable=False, default="", info=_classification("P2")
    )
    citations_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list, info=_classification("P0")
    )
    proposed_actions_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list, info=_classification("P2")
    )
    policy_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict, info=_classification("P0")
    )
    flags_json: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list, info=_classification("P0")
    )
    confidence: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, info=_classification("P0")
    )
    created_at: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, default=_now, index=True, info=_classification("P0")
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        AwareDateTime(), nullable=True, info=_classification("P0")
    )
    decided_by: Mapped[str | None] = mapped_column(
        String(120), nullable=True, info=_classification("P0")
    )
    graph_thread_id: Mapped[str | None] = mapped_column(
        String(120), nullable=True, info=_classification("P0")
    )
    action_results_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list, info=_classification("P0")
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','sent','rejected','failed','superseded')", name="status"
        ),
    )


class DraftRevisionRow(Base):
    __tablename__ = "draft_revisions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, info=_classification("P0"))
    draft_id: Mapped[str] = mapped_column(
        ForeignKey("drafts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        info=_classification("P0"),
    )
    rev: Mapped[int] = mapped_column(Integer, nullable=False, info=_classification("P0"))
    author_kind: Mapped[str] = mapped_column(String(16), nullable=False, info=_classification("P0"))
    user_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, info=_classification("P0")
    )
    body_text: Mapped[str] = mapped_column(Text, nullable=False, info=_classification("P2"))
    subject: Mapped[str] = mapped_column(
        Text, nullable=False, default="", info=_classification("P1")
    )
    diff_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict, info=_classification("P2")
    )
    diff_stats_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict, info=_classification("P0")
    )
    created_at: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, default=_now, info=_classification("P0")
    )

    __table_args__ = (
        UniqueConstraint("draft_id", "rev", name="uq_draft_revisions_draft_id_rev"),
        CheckConstraint("author_kind IN ('agent','operator')", name="author_kind"),
    )


class AuditEventRow(Base):
    __tablename__ = "audit_events"

    seq: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True, info=_classification("P0")
    )
    ts: Mapped[str] = mapped_column(String(40), nullable=False, info=_classification("P0"))
    actor: Mapped[str] = mapped_column(String(120), nullable=False, info=_classification("P0"))
    event: Mapped[str] = mapped_column(
        String(80), nullable=False, index=True, info=_classification("P0")
    )
    subject_type: Mapped[str] = mapped_column(
        String(40), nullable=False, info=_classification("P0")
    )
    subject_id: Mapped[str] = mapped_column(
        String(120), nullable=False, index=True, info=_classification("P0")
    )
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, info=_classification("P0"))
    prev_hash: Mapped[str] = mapped_column(String(64), nullable=False, info=_classification("P0"))
    hash: Mapped[str] = mapped_column(String(64), nullable=False, info=_classification("P0"))


class TraceRow(Base):
    __tablename__ = "traces"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, info=_classification("P0"))
    run_id: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True, info=_classification("P0")
    )
    message_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, info=_classification("P0")
    )
    ticket_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, info=_classification("P0")
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="running", info=_classification("P0")
    )
    started_at: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, default=_now, info=_classification("P0")
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        AwareDateTime(), nullable=True, info=_classification("P0")
    )
    tokens_in: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, info=_classification("P0")
    )
    tokens_out: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, info=_classification("P0")
    )
    model: Mapped[str] = mapped_column(
        String(120), nullable=False, default="", info=_classification("P0")
    )
    outcome: Mapped[str | None] = mapped_column(
        String(20), nullable=True, info=_classification("P0")
    )


class TraceSpanRow(Base):
    __tablename__ = "trace_spans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, info=_classification("P0"))
    trace_id: Mapped[str] = mapped_column(
        ForeignKey("traces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        info=_classification("P0"),
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False, info=_classification("P0"))
    node: Mapped[str] = mapped_column(String(80), nullable=False, info=_classification("P0"))
    started_at: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, info=_classification("P0")
    )
    duration_ms: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, info=_classification("P0")
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="ok", info=_classification("P0")
    )
    detail_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict, info=_classification("P0")
    )

    __table_args__ = (UniqueConstraint("trace_id", "seq", name="uq_trace_spans_trace_id_seq"),)


class KbDocumentRow(Base):
    __tablename__ = "kb_documents"

    id: Mapped[str] = mapped_column(String(120), primary_key=True, info=_classification("P0"))
    title: Mapped[str] = mapped_column(String(255), nullable=False, info=_classification("P0"))
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, info=_classification("P0")
    )
    updated: Mapped[date] = mapped_column(Date, nullable=False, info=_classification("P0"))
    classification: Mapped[str] = mapped_column(
        String(16), nullable=False, info=_classification("P0")
    )
    scope: Mapped[str] = mapped_column(
        String(16), nullable=False, index=True, info=_classification("P0")
    )
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, info=_classification("P0"))


class KbChunkRow(Base):
    __tablename__ = "kb_chunks"

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True, info=_classification("P0")
    )
    doc_id: Mapped[str] = mapped_column(
        ForeignKey("kb_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        info=_classification("P0"),
    )
    ord: Mapped[int] = mapped_column(Integer, nullable=False, info=_classification("P0"))
    heading: Mapped[str] = mapped_column(
        String(255), nullable=False, default="", info=_classification("P0")
    )
    text: Mapped[str] = mapped_column(Text, nullable=False, info=_classification("P0"))
    scope: Mapped[str] = mapped_column(
        String(16), nullable=False, index=True, info=_classification("P0")
    )

    __table_args__ = (UniqueConstraint("doc_id", "ord", name="uq_kb_chunks_doc_id_ord"),)


class KbMetaRow(Base):
    __tablename__ = "kb_meta"

    key: Mapped[str] = mapped_column(String(40), primary_key=True, info=_classification("P0"))
    value: Mapped[str] = mapped_column(Text, nullable=False, info=_classification("P0"))
    updated_at: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, default=_now, info=_classification("P0")
    )


class AutoSendLogRow(Base):
    __tablename__ = "auto_send_log"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, info=_classification("P0"))
    ts: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, default=_now, info=_classification("P0")
    )
    recipient_hash: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True, info=_classification("P0")
    )
    kind: Mapped[str] = mapped_column(String(8), nullable=False, info=_classification("P0"))
    ticket_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, info=_classification("P0")
    )

    __table_args__ = (CheckConstraint("kind IN ('auto','ack')", name="kind"),)


class EvalRunRow(Base):
    __tablename__ = "eval_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, info=_classification("P0"))
    started_at: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, default=_now, info=_classification("P0")
    )
    model: Mapped[str] = mapped_column(String(120), nullable=False, info=_classification("P0"))
    provider: Mapped[str] = mapped_column(String(40), nullable=False, info=_classification("P0"))
    summary_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict, info=_classification("P0")
    )


class EvalResultRow(Base):
    __tablename__ = "eval_results"

    run_id: Mapped[str] = mapped_column(
        ForeignKey("eval_runs.id", ondelete="CASCADE"), primary_key=True, info=_classification("P0")
    )
    scenario_id: Mapped[str] = mapped_column(
        String(20), primary_key=True, info=_classification("P0")
    )
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False, info=_classification("P0"))
    detail_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict, info=_classification("P0")
    )
    latency_ms: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, info=_classification("P0")
    )


class SettingsKvRow(Base):
    __tablename__ = "settings_kv"

    key: Mapped[str] = mapped_column(String(80), primary_key=True, info=_classification("P0"))
    value_json: Mapped[Any] = mapped_column(
        JSON, nullable=False, default=dict, info=_classification("P0")
    )
    updated_by: Mapped[str | None] = mapped_column(
        String(120), nullable=True, info=_classification("P0")
    )
    updated_at: Mapped[datetime] = mapped_column(
        AwareDateTime(), nullable=False, default=_now, info=_classification("P0")
    )


class ProcessedIdRow(Base):
    __tablename__ = "processed_ids"

    account_id: Mapped[str] = mapped_column(
        String(64), primary_key=True, info=_classification("P0")
    )
    key: Mapped[str] = mapped_column(String(255), primary_key=True, info=_classification("P0"))


# Explicit indexes that the schema marks with ``*`` where ``index=True`` on a
# single column would not be enough (composite lookup paths).
Index(
    "ix_mail_messages_account_folder_uid",
    MailMessageRow.account_id,
    MailMessageRow.folder,
    MailMessageRow.uid,
)
Index("ix_threads_status_last_message", ThreadRow.status, ThreadRow.last_message_at)
Index("ix_tickets_status_sla", TicketRow.status, TicketRow.sla_due_at)
Index("ix_drafts_status_created", DraftRow.status, DraftRow.created_at)
