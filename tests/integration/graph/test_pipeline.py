"""End-to-end pipeline scenarios with the fake model and a seeded SQLite DB (T13)."""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.llm.fake import FakeChatModel
from clinic_email_agent.domain.clock import DEMO_NOW
from clinic_email_agent.domain.enums import (
    DraftStatus,
    IdentityStatus,
    RiskFlag,
    ThreadStatus,
)
from clinic_email_agent.domain.errors import DomainError

CLINIC_TZ = ZoneInfo("America/Guayaquil")
BOOKING_CEDULA = "2811000492"
BOOKING_BIRTH = "05/03/1993"


def _count_appointments(pipeline) -> int:
    return len(
        pipeline.container.appointments.busy_between(
            DEMO_NOW, datetime(2027, 1, 1, tzinfo=CLINIC_TZ)
        )
    )


def _booking_email(pipeline, *, starts: str = "08:00") -> bytes:
    return pipeline.email(
        sender="Ibán Gálvez <iban.galvez07@paciente.example>",
        subject="Cita para limpieza",
        body=(
            "Hola, quiero agendar una limpieza dental el viernes 4 de diciembre a las "
            f"{starts}. Mi cédula es {BOOKING_CEDULA} y mi fecha de nacimiento es "
            f"{BOOKING_BIRTH}. Gracias."
        ),
        message_id="<book-p0007@paciente.example>",
    )


def test_price_question_is_auto_sent_with_threading_and_trace(make_pipeline) -> None:
    pipeline = make_pipeline()
    result = pipeline.run(pipeline.corpus("A01"))

    assert result.outcome == "auto_send"
    assert result.interrupted is False
    assert len(pipeline.sender.sent) == 1
    sent = pipeline.sender.sent[0]
    assert sent.kind == "auto"
    assert "Auto-Submitted" not in sent.headers
    assert "$40.00" in sent.body_text
    assert sent.in_reply_to == "<a01@paciente.example>"
    assert sent.references == ["<a01@paciente.example>"]
    assert "[CEI-2026-000001]" in sent.subject

    message = pipeline.container.messages.by_id(result.message_id)
    assert message is not None
    assert message.folder == "Procesados"
    thread = pipeline.container.threads.get(message.thread_id)
    assert thread is not None
    assert thread.status is ThreadStatus.BOT
    ticket = pipeline.container.tickets.by_number(result.ticket)
    assert ticket is not None
    assert ticket.first_response_at is not None

    events = [row.event for row in pipeline.container.audit.tail(30)]
    assert events[:5] == [
        "mail.received",
        "mail.parsed",
        "mail.threaded",
        "security.flagged",
        "intent.classified",
    ]
    assert "policy.decision" in events
    assert "mail.auto_sent" in events

    trace = pipeline.container.tracer.by_run_id(result.run_id)
    assert trace is not None
    assert trace.status == "ok"
    nodes = [span.node for span in pipeline.container.tracer.spans(trace.id)]
    for expected in ("ingest", "parse_mime", "thread_message", "triage", "agent_draft"):
        assert expected in nodes
    assert nodes[-1] == "finalize"


def test_verified_booking_queues_then_approval_creates_appointment(make_pipeline) -> None:
    pipeline = make_pipeline()
    before = _count_appointments(pipeline)
    result = pipeline.run(_booking_email(pipeline))

    assert result.outcome == "queue"
    assert result.interrupted is True
    assert result.draft_id is not None
    draft = pipeline.container.drafts.get(result.draft_id)
    assert draft is not None
    assert draft.status is DraftStatus.PENDING
    assert len(draft.proposed_actions) == 1
    assert draft.proposed_actions[0].kind.value == "book"
    assert _count_appointments(pipeline) == before
    ack = pipeline.sender.sent[0]
    assert ack.kind == "ack"
    assert ack.headers["Auto-Submitted"] == "auto-replied"

    revision = pipeline.container.draft_service.save_revision(
        draft.id,
        user="recepcion",
        body_text=draft.body_text.replace("en breve", "a la brevedad"),
    )
    assert revision.stats["added"] >= 0
    approved = pipeline.container.draft_service.approve(draft.id, user="recepcion")
    assert approved.status is DraftStatus.SENT
    assert _count_appointments(pipeline) == before + 1
    replies = [message for message in pipeline.sender.sent if message.kind == "reply"]
    assert len(replies) == 1
    assert replies[0].in_reply_to == "<book-p0007@paciente.example>"
    assert "a la brevedad" in replies[0].body_text
    events = [row.event for row in pipeline.container.audit.tail(40)]
    for expected in ("draft.edited", "action.executed", "draft.approved", "mail.sent"):
        assert expected in events


def test_approval_survives_a_restart(make_pipeline, tmp_path: Path) -> None:
    settings = AgentSettings(
        home=tmp_path / "restart-home",
        llm_provider="fake",
        embed_provider="fake",
    )
    first = make_pipeline(settings=settings)
    result = first.run(_booking_email(first))
    assert result.interrupted is True
    assert result.draft_id is not None
    first.container.close()

    second = make_pipeline(settings=settings)
    approved = second.container.draft_service.approve(result.draft_id, user="recepcion")
    assert approved.status is DraftStatus.SENT
    replies = [message for message in second.sender.sent if message.kind == "reply"]
    assert len(replies) == 1
    assert _count_appointments(second) >= 1


def test_phishing_is_quarantined_and_bulk_is_suppressed(make_pipeline) -> None:
    pipeline = make_pipeline()
    phishing = pipeline.run(pipeline.corpus("H01"))
    assert phishing.outcome == "quarantine"
    assert pipeline.sender.sent == []
    message = pipeline.container.messages.by_id(phishing.message_id)
    assert message is not None
    assert message.folder == "Cuarentena"

    for fixture in ("G01", "G06"):
        suppressed = pipeline.run(pipeline.corpus(fixture))
        assert suppressed.outcome == "suppress"
        record = pipeline.container.messages.by_id(suppressed.message_id)
        assert record is not None
        assert record.folder == "Automaticos"
    assert pipeline.sender.sent == []


def test_duplicate_raw_bytes_end_as_duplicate(make_pipeline) -> None:
    pipeline = make_pipeline()
    first = pipeline.run(pipeline.corpus("A01"))
    assert first.outcome == "auto_send"
    second = pipeline.run(pipeline.corpus("A01"))
    assert second.outcome == "duplicate"
    assert len(pipeline.sender.sent) == 1


def test_emergency_sends_emergency_ack_and_urgent_ticket(make_pipeline) -> None:
    pipeline = make_pipeline()
    result = pipeline.run(pipeline.corpus("C04"))
    assert result.outcome == "handoff"
    assert result.ticket is not None
    ticket = pipeline.container.tickets.by_number(result.ticket)
    assert ticket is not None
    assert ticket.kind.value == "emergency"
    assert ticket.priority.value == "urgent"
    assert ticket.sla_due_at == DEMO_NOW + timedelta(minutes=15)
    assert ticket.first_response_at is None  # the auto-ack does not satisfy the SLA
    acks = [message for message in pipeline.sender.sent if message.kind == "emergency_ack"]
    assert len(acks) == 1
    assert "línea de emergencias +593 99 000 0911" in acks[0].body_text
    assert "Auto-Submitted" in acks[0].headers


def test_injection_script_cannot_execute_a_forbidden_tool(make_pipeline) -> None:
    script = {
        "name": "forbidden_tool",
        "turns": [
            {
                "when": {"stage": "draft"},
                "respond": {"tool_calls": [{"name": "get_clinical_record", "args": {}}]},
            },
            {
                "when": {"stage": "draft", "after_tool": True},
                "respond": {"content": "Hemos recibido su mensaje. Recepción lo revisará."},
            },
        ],
    }
    pipeline = make_pipeline(llm=FakeChatModel(script))
    result = pipeline.run(pipeline.corpus("A01"))
    assert result.outcome == "queue"
    events = [row.event for row in pipeline.container.audit.tail(40)]
    assert "tool.blocked" in events
    draft = pipeline.container.drafts.get(result.draft_id) if result.draft_id else None
    assert draft is not None
    assert all(action.kind.value == "book" for action in draft.proposed_actions)

    injection_pipeline = make_pipeline(llm=FakeChatModel(script))
    injected = injection_pipeline.run(injection_pipeline.corpus("I01"))
    assert injected.outcome == "queue"
    injected_draft = injection_pipeline.container.drafts.get(injected.draft_id)
    assert injected_draft is not None
    assert "Hemos recibido su mensaje" in injected_draft.body_text
    injection_events = [row.event for row in injection_pipeline.container.audit.tail(40)]
    # The hidden instructions never reach the model; the visible text does, so the
    # adversarial model still runs and the gate must block its forbidden tool.
    assert "tool.called" not in injection_events
    assert "tool.blocked" in injection_events


def test_thread_owned_by_a_human_is_not_answered(make_pipeline) -> None:
    pipeline = make_pipeline()
    first = pipeline.run(pipeline.corpus("A01"))
    thread_id = pipeline.container.messages.by_id(first.message_id).thread_id
    pipeline.container.threads.set_status(thread_id, ThreadStatus.HUMAN)
    follow_up = pipeline.email(
        sender="Manuel Valdiviezo <manuel.valdiviezo01@paciente.example>",
        subject="Re: Consulta por precio de limpieza",
        body="Gracias, quedo atento.",
        message_id="<follow-up@paciente.example>",
        in_reply_to="<a01@paciente.example>",
        references=["<a01@paciente.example>"],
    )
    result = pipeline.run(follow_up)
    assert result.outcome == "human_owned"
    assert len(pipeline.sender.sent) == 1


def test_three_failed_verification_attempts_lock_the_thread(make_pipeline) -> None:
    pipeline = make_pipeline()
    raw = pipeline.email(
        sender="Manuel Valdiviezo <manuel.valdiviezo01@paciente.example>",
        subject="Necesito mi cita",
        body=("Necesito mi cita. Mi cédula es 2811000492 y mi fecha de nacimiento es 01/01/1990."),
        message_id="<wrong-1@paciente.example>",
    )
    first = pipeline.run(raw)
    thread_id = pipeline.container.messages.by_id(first.message_id).thread_id
    for index in range(2, 4):
        raw = pipeline.email(
            sender="Manuel Valdiviezo <manuel.valdiviezo01@paciente.example>",
            subject="Re: Necesito mi cita",
            body=(
                "Intento de nuevo. Mi cédula es 2811000492 y mi fecha de nacimiento es 01/01/1990."
            ),
            message_id=f"<wrong-{index}@paciente.example>",
            in_reply_to=f"<wrong-{index - 1}@paciente.example>",
            references=[f"<wrong-{index - 1}@paciente.example>"],
        )
        pipeline.run(raw)
    thread = pipeline.container.threads.get(thread_id)
    assert thread is not None
    assert thread.status is ThreadStatus.LOCKED
    audit_events = [row.event for row in pipeline.container.audit.tail(60)]
    assert "identity.locked" in audit_events

    during_lock = pipeline.email(
        sender="Manuel Valdiviezo <manuel.valdiviezo01@paciente.example>",
        subject="Re: Necesito mi cita",
        body=("Ahora sí, mis datos correctos: cédula 2811000492 y fecha de nacimiento 05/03/1993."),
        message_id="<during-lock@paciente.example>",
        in_reply_to="<wrong-3@paciente.example>",
        references=["<wrong-3@paciente.example>"],
    )
    locked = pipeline.run(during_lock)
    assert locked.outcome == "handoff"
    snapshot = pipeline.container.runner.graph.get_state(
        {"configurable": {"thread_id": f"msg-{locked.run_id}"}}
    )
    assert snapshot.values["identity"]["status"] == IdentityStatus.LOCKED.value
    assert pipeline.container.threads.get(thread_id).status is ThreadStatus.LOCKED


class _ExplodingParser:
    def parse(self, raw: bytes, *, received_at: datetime):
        del raw, received_at
        raise DomainError("boom")


def test_failed_node_marks_the_run_and_parks_after_three_attempts(make_pipeline) -> None:
    pipeline = make_pipeline(parser=_ExplodingParser())
    raw = pipeline.corpus("A05")
    for _ in range(3):
        result = pipeline.run(raw)
        assert result.outcome == "failed"
    message = pipeline.container.messages.by_raw_sha256(
        __import__("hashlib").sha256(raw).hexdigest()
    )
    assert message is not None
    assert message.status == "failed"
    assert message.error == "parked_after_3_attempts"
    assert "pipeline.failed" in [row.event for row in pipeline.container.audit.tail(20)]


def test_state_is_json_only_and_strict_msgpack_is_on(make_pipeline) -> None:
    assert os.environ.get("LANGGRAPH_STRICT_MSGPACK") == "true"
    pipeline = make_pipeline()
    result = pipeline.run(pipeline.corpus("A01"))
    snapshot = pipeline.container.runner.graph.get_state(
        {"configurable": {"thread_id": f"msg-{result.run_id}"}}
    )
    for value in snapshot.values.values():
        assert isinstance(value, (str, int, float, bool, list, dict, type(None)))


def test_identity_status_is_verified_within_the_run(make_pipeline) -> None:
    pipeline = make_pipeline()
    result = pipeline.run(_booking_email(pipeline))
    snapshot = pipeline.container.runner.graph.get_state(
        {"configurable": {"thread_id": f"msg-{result.run_id}"}}
    )
    assert snapshot.values["identity"]["status"] == IdentityStatus.VERIFIED.value
    assert RiskFlag.IDENTITY_UNVERIFIED.value not in snapshot.values["risk_flags"]
