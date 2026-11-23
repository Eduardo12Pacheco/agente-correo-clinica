"""Dependencies of the compiled graph, all behind application ports."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from clinic_email_agent.application.ports.audit import AuditPort
from clinic_email_agent.application.ports.events import EventBusPort
from clinic_email_agent.application.ports.knowledge import KnowledgePort
from clinic_email_agent.application.ports.llm import ChatModelPort
from clinic_email_agent.application.ports.mail import SenderPort
from clinic_email_agent.application.ports.parser import EmailParserPort
from clinic_email_agent.application.ports.rawstore import RawStorePort
from clinic_email_agent.application.ports.repositories import (
    AnalysisRepo,
    AppointmentRepo,
    AutoSendLogRepo,
    DraftRepo,
    MessageRepo,
    PatientRepo,
    ThreadRepo,
    TicketRepo,
)
from clinic_email_agent.application.ports.tracing import TracerPort
from clinic_email_agent.application.services.ack import AckService
from clinic_email_agent.application.services.drafts import DraftService
from clinic_email_agent.application.tools.gate import ToolGate
from clinic_email_agent.domain.calendar import BusinessCalendar
from clinic_email_agent.domain.clock import Clock
from clinic_email_agent.domain.policy.classification import Clearance
from clinic_email_agent.domain.policy.output_filter import AllowedFacts, OutputFilter


@dataclass(frozen=True)
class PipelineSettings:
    """Effective pipeline limits, mapped from ``AgentSettings`` by the container."""

    auto_send_enabled: bool = True
    auto_send_threshold: float = 0.85
    ack_enabled: bool = True
    tool_call_limit: int = 6
    sla_first_response_minutes: int = 120
    sla_emergency_minutes: int = 15
    synthetic_data: bool = True
    account_auto_send_enabled: bool = True
    autosend_per_sender_24h: int = 3
    autosend_per_hour: int = 30
    clinic_from: str = "citas@ceibo-dental.example"
    clinic_from_name: str = "Recepción — Clínica Dental Ceibo"
    clinic_account_id: str = "sim"

    def state(self) -> dict[str, Any]:
        """JSON-safe subset stored in ``MailState.settings``."""
        return {
            "auto_send_enabled": self.auto_send_enabled,
            "auto_send_threshold": self.auto_send_threshold,
            "ack_enabled": self.ack_enabled,
            "tool_call_limit": self.tool_call_limit,
            "sla_first_response_minutes": self.sla_first_response_minutes,
            "sla_emergency_minutes": self.sla_emergency_minutes,
            "synthetic_data": self.synthetic_data,
            "account_auto_send_enabled": self.account_auto_send_enabled,
            "autosend_per_sender_24h": self.autosend_per_sender_24h,
            "autosend_per_hour": self.autosend_per_hour,
            "clinic_from": self.clinic_from,
        }


@dataclass
class GraphDeps:
    """Everything the nodes need; no adapter is imported by the application."""

    settings: PipelineSettings
    clock: Clock
    llm: ChatModelPort
    parser: EmailParserPort
    knowledge: KnowledgePort
    patients: PatientRepo
    appointments: AppointmentRepo
    threads: ThreadRepo
    messages: MessageRepo
    tickets: TicketRepo
    drafts: DraftRepo
    analyses: AnalysisRepo
    auto_send_log: AutoSendLogRepo
    audit: AuditPort
    events: EventBusPort
    tracer: TracerPort
    raw_store: RawStorePort
    sender: SenderPort
    gate: ToolGate
    ack: AckService
    draft_service: DraftService
    output_filter: OutputFilter
    calendar: BusinessCalendar
    facts: dict[str, Any] = field(default_factory=dict)
    extra_contacts: tuple[str, ...] = ()

    def allowed_facts(self, texts: list[str]) -> AllowedFacts:
        """Grounding context: tool outputs plus the clinic public contacts."""
        return AllowedFacts(texts=tuple(texts), public_contacts=self.extra_contacts)

    def clearance(self, *, patient_id: str | None, guardian_of: str | None) -> Clearance:
        """Clearance for one run; never uses P3/P4."""
        return Clearance(verified_patient_id=patient_id or guardian_of, guardian_of=guardian_of)


__all__ = ["GraphDeps", "PipelineSettings"]
