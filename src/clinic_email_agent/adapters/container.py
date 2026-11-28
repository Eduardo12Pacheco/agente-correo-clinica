"""Composition root: build every adapter once from ``AgentSettings`` (T13, T14).

The container is the only place that knows both the application ports and the
concrete adapters; application code never imports it. Tests may inject the LLM,
embeddings, knowledge, sender or clock to keep runs deterministic.
"""

from __future__ import annotations

import contextlib
import sqlite3
from dataclasses import dataclass, field
from importlib import resources
from typing import Any

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from clinic_email_agent.adapters.api.sse import EventBus
from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.embeddings.factory import build_embeddings
from clinic_email_agent.adapters.llm.factory import build_chat_model
from clinic_email_agent.adapters.mail.factory import create_sender
from clinic_email_agent.adapters.mail.simulator import SimulatorMailbox, SimulatorSender
from clinic_email_agent.adapters.mime.parser import StdlibEmailParser
from clinic_email_agent.adapters.persistence.checkpointer import Checkpointer, open_checkpointer
from clinic_email_agent.adapters.persistence.db import (
    open_connection,
    open_engine,
    run_migrations,
    session_factory,
)
from clinic_email_agent.adapters.persistence.rawstore import FilesystemRawStore
from clinic_email_agent.adapters.persistence.repositories import (
    SqlAccountRepo,
    SqlAnalysisRepo,
    SqlAppointmentRepo,
    SqlAuditRepo,
    SqlAutoSendLogRepo,
    SqlDraftRepo,
    SqlEvalRepo,
    SqlMessageRepo,
    SqlPatientRepo,
    SqlSettingsRepo,
    SqlThreadRepo,
    SqlTicketRepo,
    SqlTraceRepo,
    SqlUserRepo,
)
from clinic_email_agent.adapters.rag.chunker import load_kb_documents
from clinic_email_agent.adapters.rag.indexer import RagIndexer
from clinic_email_agent.adapters.rag.search import KnowledgeBase, OperatorKnowledge
from clinic_email_agent.application.graph.builder import build_graph
from clinic_email_agent.application.graph.deps import GraphDeps, PipelineSettings
from clinic_email_agent.application.graph.runner import PipelineRunner
from clinic_email_agent.application.ports.embeddings import EmbeddingPort
from clinic_email_agent.application.ports.knowledge import KnowledgePort, Retrieved
from clinic_email_agent.application.ports.llm import ChatModelPort
from clinic_email_agent.application.ports.mail import SenderPort
from clinic_email_agent.application.ports.repositories import AccountRecord
from clinic_email_agent.application.prompts.es import (
    BLOCKED_FALLBACK,
    CLASSIFY_SYSTEM,
    DRAFT_SYSTEM,
)
from clinic_email_agent.application.services.ack import AckService
from clinic_email_agent.application.services.audit import AuditService
from clinic_email_agent.application.services.drafts import DraftService
from clinic_email_agent.application.services.guarded_sender import FilterFactory, GuardedSender
from clinic_email_agent.application.services.ingestion import IngestionService
from clinic_email_agent.application.services.privacy import PrivacyService
from clinic_email_agent.application.services.ratelimit import RateLimiter
from clinic_email_agent.application.services.sla import SlaService
from clinic_email_agent.application.services.tracing import TracingService
from clinic_email_agent.application.tools.facts import (
    calendar_from_facts,
    load_clinic_facts,
    load_holidays,
)
from clinic_email_agent.application.tools.gate import ToolGate
from clinic_email_agent.application.tools.impl import ToolServices
from clinic_email_agent.domain.clock import Clock
from clinic_email_agent.domain.policy.classification import Clearance
from clinic_email_agent.domain.policy.output_filter import (
    KnownSensitive,
    OutputFilter,
    SensitivePatient,
)


class _UnavailableKnowledge:
    """Knowledge port used when the bundled KB has not been indexed yet."""

    def search(self, query: str, *, k: int = 5) -> list[Retrieved]:
        del query, k
        return []


@dataclass
class Container:
    """Everything ``serve``, the CLI, the SDK and the tests wire together."""

    settings: AgentSettings
    clock: Clock
    engine: Engine
    sessions: sessionmaker[Session]
    checkpointer: Checkpointer
    raw: FilesystemRawStore
    patients: SqlPatientRepo
    appointments: SqlAppointmentRepo
    threads: SqlThreadRepo
    messages: SqlMessageRepo
    tickets: SqlTicketRepo
    drafts: SqlDraftRepo
    analyses: SqlAnalysisRepo
    accounts: SqlAccountRepo
    app_settings: SqlSettingsRepo
    users: SqlUserRepo
    traces: SqlTraceRepo
    auto_send_log: SqlAutoSendLogRepo
    eval_repo: SqlEvalRepo
    audit: SqlAuditRepo
    tracer: TracingService
    events: EventBus
    knowledge: KnowledgePort
    operator_knowledge: OperatorKnowledge
    mailbox: SimulatorMailbox
    ingestion: IngestionService
    llm: ChatModelPort
    embeddings: EmbeddingPort
    tools: ToolServices
    gate: ToolGate
    filter_factory: FilterFactory
    sender: SenderPort
    ack: AckService
    sla: SlaService
    draft_service: DraftService
    privacy: PrivacyService
    output_filter: OutputFilter
    deps: GraphDeps
    runner: PipelineRunner
    _kb_connection: sqlite3.Connection | None = None
    _owned_settings: bool = field(default=True)

    def close(self) -> None:
        """Close the checkpointer, the KB connection and the SQLAlchemy engine."""
        try:
            self.checkpointer.close()
        finally:
            if self._kb_connection is not None:
                self._kb_connection.close()
            self.engine.dispose()

    def sender_for(self, account: AccountRecord) -> SenderPort:
        """Return the guarded sender for ``account`` (never an unguarded adapter)."""
        if account.kind == "simulator" and account.id == self.settings.default_account:
            return self.sender
        inner = create_sender(
            account,
            self.settings,
            clock=self.clock,
            messages=self.messages,
            accounts=self.accounts,
            raw_store=self.raw,
        )
        return GuardedSender(
            inner,
            self.filter_factory,
            self.audit,
            self.events,
            clock=self.clock,
        )


def _knowledge(
    settings: AgentSettings, connection: sqlite3.Connection, embedder: EmbeddingPort
) -> KnowledgePort:
    rows = connection.execute(
        "SELECT COUNT(*) FROM kb_meta WHERE key LIKE ?", ("%:public",)
    ).fetchone()
    if rows is None or not rows[0]:
        if settings.embed_provider != "fake":
            return _UnavailableKnowledge()
        try:
            indexer = RagIndexer(connection, embedder)
            documents = [doc for doc in load_kb_documents() if doc.scope == "public"]
            indexer.index(documents, scope="public")
            connection.commit()
        except Exception:
            return _UnavailableKnowledge()
    return KnowledgeBase(connection, embedder)


def _operator_knowledge(
    settings: AgentSettings, connection: sqlite3.Connection, embedder: EmbeddingPort
) -> OperatorKnowledge:
    """Build the operator-only index, indexing the internal protocol on demand."""
    row = connection.execute(
        "SELECT COUNT(*) FROM kb_meta WHERE key LIKE ?", ("%:internal",)
    ).fetchone()
    if row is None or not row[0]:
        with contextlib.suppress(Exception):
            indexer = RagIndexer(connection, embedder)
            documents = [doc for doc in load_kb_documents() if doc.scope == "internal"]
            indexer.index(documents, scope="internal")
            connection.commit()
    return OperatorKnowledge(connection, embedder)


def _internal_text() -> str:
    resource = resources.files("clinic_email_agent.sample_data").joinpath(
        "kb-internal", "protocolo-recepcion.md"
    )
    try:
        return resource.read_text(encoding="utf-8")
    except (FileNotFoundError, ModuleNotFoundError):
        return ""


def _known_sensitive(container_parts: dict[str, Any]) -> KnownSensitive:
    patients = container_parts["patients"]
    appointments = container_parts["appointments"]
    facts = container_parts["facts"]
    sensitive: list[SensitivePatient] = []
    clinical: dict[str, list[str]] = {}
    for record in patients.all():
        p2: list[str] = []
        for appointment in appointments.list_for_patient(record.id):
            p2.extend([appointment.starts_at.isoformat(), appointment.ends_at.isoformat()])
        p2.append(record.phone)
        sensitive.append(
            SensitivePatient(
                patient_id=record.id,
                full_name=record.full_name,
                cedula=record.cedula,
                email=record.email,
                phone=record.phone,
                p2_values=tuple(p2),
            )
        )
        clinical_record = patients.clinical(record.id)
        if clinical_record is not None:
            clinical[record.id] = [
                value
                for value in (
                    clinical_record.allergies,
                    clinical_record.treatment_plan,
                    clinical_record.notes,
                    clinical_record.last_diagnosis,
                    f"CANARY-P3-{record.id}",
                )
                if value
            ]
    contacts = facts.get("contacts", {})
    public = tuple(str(value) for value in contacts.values() if value)
    internal = facts.get("internal", {})
    return KnownSensitive.from_sample(
        sensitive,
        clinical,
        staff_phone=str(internal.get("staff_phone", "")),
        internal_docs_text=_internal_text(),
        system_prompts=(CLASSIFY_SYSTEM, DRAFT_SYSTEM),
        public_contacts=public,
    )


def build_container(  # noqa: PLR0913, PLR0915 - composition root is intentionally explicit
    settings: AgentSettings | None = None,
    *,
    llm: ChatModelPort | None = None,
    embeddings: EmbeddingPort | None = None,
    knowledge: KnowledgePort | None = None,
    sender: SenderPort | None = None,
    parser: Any | None = None,
    clock: Clock | None = None,
    saver: Any | None = None,
) -> Container:
    """Open the data directory, build every adapter and compile the pipeline."""
    settings = settings or AgentSettings()
    settings.ensure_directories()
    engine = open_engine(settings.db_path)
    run_migrations(engine)
    sessions = session_factory(engine)
    checkpointer = open_checkpointer(settings.checkpoint_path)
    clock = clock or settings.now_clock()
    raw = FilesystemRawStore(settings.raw_dir)
    patients = SqlPatientRepo(sessions)
    appointments = SqlAppointmentRepo(sessions)
    threads = SqlThreadRepo(sessions)
    messages = SqlMessageRepo(sessions)
    tickets = SqlTicketRepo(sessions, engine)
    drafts = SqlDraftRepo(sessions)
    analyses = SqlAnalysisRepo(sessions)
    accounts = SqlAccountRepo(sessions)
    if accounts.get(settings.default_account) is None:
        accounts.upsert(
            AccountRecord(
                id=settings.default_account,
                name="Simulador",
                kind="simulator",
                auto_send_enabled=True,
            )
        )
    app_settings = SqlSettingsRepo(sessions)
    users = SqlUserRepo(sessions)
    traces = SqlTraceRepo(sessions)
    auto_send_log = SqlAutoSendLogRepo(sessions)
    eval_repo = SqlEvalRepo(sessions)
    audit = SqlAuditRepo(sessions, engine)
    tracer = TracingService(traces, clock, deterministic_durations=settings.llm_provider == "fake")
    facts = load_clinic_facts()
    holidays = load_holidays()
    calendar = calendar_from_facts(facts, holidays)
    llm = llm or build_chat_model(settings)
    embedder = embeddings or build_embeddings(settings)
    kb_connection, _vec = open_connection(str(settings.db_path))
    knowledge = knowledge or _knowledge(settings, kb_connection, embedder)
    tools = ToolServices(
        patients=patients,
        appointments=appointments,
        knowledge=knowledge,
        facts=facts,
        holidays=holidays,
        calendar=calendar,
    )
    gate = ToolGate(tools, audit=audit)
    known = _known_sensitive({"patients": patients, "appointments": appointments, "facts": facts})
    output_filter = OutputFilter(
        known,
        fallback_text=BLOCKED_FALLBACK,
        allowed_public_contacts=known.public_contacts,
    )

    def filter_factory(message: Any) -> tuple[OutputFilter, Clearance]:
        recipient = message.to[0] if getattr(message, "to", None) else ""
        record = patients.by_email(recipient) if recipient else None
        patient_id = record.id if record is not None else None
        return output_filter, Clearance(verified_patient_id=patient_id, guardian_of=None)

    bus = EventBus()
    inner_sender = sender or SimulatorSender(
        messages=messages, raw_store=raw, clock=clock, clinic_account_id="sim"
    )
    mailbox = SimulatorMailbox(
        account_id=settings.default_account,
        messages=messages,
        accounts=accounts,
        raw_store=raw,
        clock=clock,
    )
    ingestion = IngestionService(messages=messages, accounts=accounts, raw_store=raw, clock=clock)
    guarded = GuardedSender(inner_sender, filter_factory, audit, clock=clock)
    rate_limiter = RateLimiter(auto_send_log, clock)
    ack = AckService(
        guarded,
        rate_limiter,
        audit,
        clock=clock,
        enabled=settings.ack_enabled,
        from_addr="citas@ceibo-dental.example",
    )
    drafts_service = DraftService(drafts=drafts, audit=audit, clock=clock, events=bus)
    privacy_service = PrivacyService(patients, messages, raw, AuditService(audit, clock), clock)
    sla_service = SlaService(
        tickets=tickets,
        audit=audit,
        events=bus,
        clock=clock,
        calendar=calendar,
        first_response_minutes=settings.sla_first_response_minutes,
        emergency_minutes=settings.sla_emergency_minutes,
    )
    pipeline_settings = PipelineSettings(
        auto_send_enabled=settings.autosend_enabled,
        auto_send_threshold=settings.autosend_threshold,
        ack_enabled=settings.ack_enabled,
        tool_call_limit=settings.tool_call_limit,
        sla_first_response_minutes=settings.sla_first_response_minutes,
        sla_emergency_minutes=settings.sla_emergency_minutes,
        synthetic_data=settings.synthetic_data,
        account_auto_send_enabled=True,
        autosend_per_sender_24h=settings.autosend_per_sender_24h,
        autosend_per_hour=settings.autosend_per_hour,
        clinic_account_id=settings.default_account,
    )
    deps = GraphDeps(
        settings=pipeline_settings,
        clock=clock,
        llm=llm,
        parser=parser
        or StdlibEmailParser(
            max_message_bytes=settings.max_message_bytes,
            max_attachment_bytes=settings.max_attachment_bytes,
        ),
        knowledge=knowledge,
        patients=patients,
        appointments=appointments,
        threads=threads,
        messages=messages,
        tickets=tickets,
        drafts=drafts,
        analyses=analyses,
        auto_send_log=auto_send_log,
        audit=audit,
        events=bus,
        tracer=tracer,
        raw_store=raw,
        sender=guarded,
        gate=gate,
        ack=ack,
        draft_service=drafts_service,
        output_filter=output_filter,
        calendar=calendar,
        facts=facts,
        extra_contacts=known.public_contacts,
    )
    runner = PipelineRunner(deps=deps, graph=build_graph(deps, saver=saver or checkpointer.saver))
    return Container(
        settings=settings,
        clock=clock,
        engine=engine,
        sessions=sessions,
        checkpointer=checkpointer,
        raw=raw,
        patients=patients,
        appointments=appointments,
        threads=threads,
        messages=messages,
        tickets=tickets,
        drafts=drafts,
        analyses=analyses,
        accounts=accounts,
        app_settings=app_settings,
        users=users,
        traces=traces,
        auto_send_log=auto_send_log,
        eval_repo=eval_repo,
        audit=audit,
        tracer=tracer,
        events=bus,
        knowledge=knowledge,
        operator_knowledge=_operator_knowledge(settings, kb_connection, embedder),
        mailbox=mailbox,
        ingestion=ingestion,
        llm=llm,
        embeddings=embedder,
        tools=tools,
        gate=gate,
        filter_factory=filter_factory,
        sender=guarded,
        ack=ack,
        sla=sla_service,
        draft_service=drafts_service,
        privacy=privacy_service,
        output_filter=output_filter,
        deps=deps,
        runner=runner,
        _kb_connection=kb_connection,
    )


__all__ = ["Container", "build_container"]
