"""Frozen pydantic models exchanged between the domain and its ports."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from clinic_email_agent.domain.enums import (
    ActionKind,
    AttachmentKind,
    AuthResult,
    DataClass,
    DraftKind,
    HiddenSegmentKind,
    IdentityStatus,
    Intent,
    IntentSource,
    MailCategory,
    Outcome,
    Priority,
    RiskFlag,
    RiskLevel,
    TicketKind,
)


class DomainModel(BaseModel):
    """Base model: immutable, closed to unknown fields and JSON-safe."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class Address(DomainModel):
    name: str | None = None
    addr: str
    domain: str = ""

    @field_validator("domain")
    @classmethod
    def _lower_domain(cls, value: str) -> str:
        return value.strip().lower()

    @model_validator(mode="after")
    def _derive_domain(self) -> Address:
        if not self.domain and "@" in self.addr:
            derived = self.addr.rsplit("@", 1)[1].strip().lower()
            object.__setattr__(self, "domain", derived)
        return self


class Link(DomainModel):
    text: str
    href: str
    domain: str = ""
    display_domain: str | None = None

    @field_validator("domain")
    @classmethod
    def _lower_link_domain(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("display_domain")
    @classmethod
    def _lower_display_domain(cls, value: str | None) -> str | None:
        return value.strip().lower() if value is not None else None


class HiddenSegment(DomainModel):
    kind: HiddenSegmentKind
    text: str
    technique: str
    # Character offset in the visible body where the hidden span appeared, when
    # the extractor can determine it.  The API exposes it so the operator UI can
    # render the neutralised span in place (D17/T30).
    offset: int | None = Field(default=None, ge=0)


class Attachment(DomainModel):
    filename: str
    content_type: str
    size: int = Field(ge=0)
    sha256: str
    kind: AttachmentKind
    text: str | None = None
    note: str | None = None
    flags: list[RiskFlag] = Field(default_factory=list)


class ParsedEmail(DomainModel):
    message_id: str | None = None
    in_reply_to: str | None = None
    references: list[str] = Field(default_factory=list)
    subject: str = ""
    from_: Address
    reply_to: Address | None = None
    to: list[Address] = Field(default_factory=list)
    cc: list[Address] = Field(default_factory=list)
    date: datetime
    headers: dict[str, str] = Field(default_factory=dict)
    body_text: str = ""
    body_new: str = ""
    quoted_text: str = ""
    forwarded_text: str = ""
    signature_text: str = ""
    links: list[Link] = Field(default_factory=list)
    hidden_segments: list[HiddenSegment] = Field(default_factory=list)
    attachments: list[Attachment] = Field(default_factory=list)
    language_hint: str | None = None
    report_type: str | None = None
    parse_warnings: list[str] = Field(default_factory=list)
    raw_sha256: str = ""
    size: int = Field(default=0, ge=0)

    @field_validator("headers")
    @classmethod
    def _normalise_headers(cls, value: dict[str, str]) -> dict[str, str]:
        return {name.lower(): content for name, content in value.items()}

    @field_validator("date")
    @classmethod
    def _require_aware_date(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("date must be timezone-aware")
        return value

    @property
    def visible_text(self) -> str:
        """Text the LLM and the UI may show (quoted text is excluded)."""
        return self.body_new


class InjectionFinding(DomainModel):
    kind: str
    severity: Literal["low", "medium", "high"]
    evidence: str
    source: Literal["body_new", "quoted", "hidden", "attachment", "subject"]


class Signal(DomainModel):
    code: str
    weight: float = Field(ge=0.0, le=1.0)
    evidence: str = ""


class AuthResults(DomainModel):
    spf: AuthResult = AuthResult.UNKNOWN
    dkim: AuthResult = AuthResult.UNKNOWN
    dmarc: AuthResult = AuthResult.UNKNOWN


class SecurityAssessment(DomainModel):
    category: MailCategory = MailCategory.REQUEST
    phishing_score: float = Field(default=0.0, ge=0.0, le=1.0)
    spam_score: float = Field(default=0.0, ge=0.0, le=1.0)
    signals: list[Signal] = Field(default_factory=list)
    auth: AuthResults = Field(default_factory=AuthResults)
    injection: list[InjectionFinding] = Field(default_factory=list)
    flags: list[RiskFlag] = Field(default_factory=list)


class IntentResult(DomainModel):
    label: Intent
    confidence: float = Field(ge=0.0, le=1.0)
    source: IntentSource
    rule_label: Intent | None = None
    llm_label: Intent | None = None
    needs_personal_data: bool = False


class Entities(DomainModel):
    dates: list[date] = Field(default_factory=list)
    times: list[time] = Field(default_factory=list)
    cedulas: list[str] = Field(default_factory=list)
    birth_dates: list[date] = Field(default_factory=list)
    service_codes: list[str] = Field(default_factory=list)
    branch: str | None = None
    practitioner: str | None = None
    consent_lopdp: bool = False
    wants_registration: bool = False


class IdentityState(DomainModel):
    status: IdentityStatus = IdentityStatus.NOT_REQUESTED
    patient_id: str | None = None
    guardian_of: str | None = None
    attempts: int = Field(default=0, ge=0)
    locked_until: datetime | None = None
    factors_found: list[str] = Field(default_factory=list)
    signals: list[str] = Field(default_factory=list)
    public_reason: str | None = None


class Citation(DomainModel):
    n: int = Field(gt=0)
    title: str
    doc_id: str
    chunk_id: str
    version: int = 1
    snippet: str = ""


class ProposedAction(DomainModel):
    kind: ActionKind
    args: dict[str, Any] = Field(default_factory=dict)
    human_text: str
    risk: RiskLevel
    idempotency_key: str


class DraftContent(DomainModel):
    subject: str
    body_text: str
    to: list[str] = Field(default_factory=list)
    cc: list[str] = Field(default_factory=list)
    in_reply_to: str | None = None
    references: list[str] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    max_class: DataClass = DataClass.P0
    kind: DraftKind = DraftKind.REPLY


class PolicyDecision(DomainModel):
    outcome: Outcome
    reasons: list[str] = Field(default_factory=list)
    rule_id: str
    risk_level: RiskLevel
    ack_allowed: bool
    ticket_kind: TicketKind | None = None
    priority: Priority = Priority.NORMAL
