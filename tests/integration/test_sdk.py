"""SDK facade over the real pipeline with the fake model and a seeded DB (S66)."""

from __future__ import annotations

from pathlib import Path

from clinic_email_agent import (
    ClinicMailAgent,
    DraftStatus,
    InboundEmail,
    create_agent,
)
from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.persistence.repositories import (
    SqlAppointmentRepo,
    SqlPatientRepo,
    SqlSeedStore,
)
from clinic_email_agent.application.services.seeding import seed
from tests.support.fakes import FakeSender

CORPUS = Path("corpus") / "eml"


def _agent(tmp_path: Path, sender: FakeSender | None = None) -> ClinicMailAgent:
    settings = AgentSettings(home=tmp_path / "sdk-home", llm_provider="fake", embed_provider="fake")
    agent = create_agent(settings, sender=sender or FakeSender())
    container = agent.container
    seed(
        store=SqlSeedStore(container.sessions),
        patients=SqlPatientRepo(container.sessions),
        appointments=SqlAppointmentRepo(container.sessions),
    )
    return agent


def test_handle_email_auto_sends_and_returns_typed_events(tmp_path: Path) -> None:
    sender = FakeSender()
    agent = _agent(tmp_path, sender)
    try:
        result = agent.handle_email((CORPUS / "A01.eml").read_bytes())
        assert result.outcome == "auto_send"
        assert result.ticket is not None
        assert result.draft_id is None
        assert len(sender.sent) == 1
        assert "email_received" in [event.type for event in result.events]
        assert "policy_decided" in [event.type for event in result.events]
        assert "email_sent" in [event.type for event in result.events]
        assert agent.verify_audit().ok is True
    finally:
        agent.close()


def test_inbound_email_queues_then_approval_sends(tmp_path: Path) -> None:
    sender = FakeSender()
    agent = _agent(tmp_path, sender)
    try:
        message = InboundEmail(
            from_="Ibán Gálvez <iban.galvez07@paciente.example>",
            subject="Cita para limpieza",
            body=(
                "Hola, quiero agendar una limpieza dental el viernes 4 de diciembre a las "
                "08:00. Mi cédula es 2811000492 y mi fecha de nacimiento es 05/03/1993."
            ),
        )
        result = agent.handle_email(message)
        assert result.outcome == "queue"
        assert result.draft_id is not None
        drafts = agent.list_drafts(DraftStatus.PENDING)
        assert [draft.id for draft in drafts] == [result.draft_id]
        view = agent.get_draft(result.draft_id)
        assert view.proposed_actions
        assert view.ticket_id is not None

        approved = agent.approve_draft(
            view.id, "recepcion", body_text=view.body_text + "\n\nGracias por su mensaje."
        )
        assert approved.status is DraftStatus.SENT
        assert [item.kind for item in sender.sent] == ["ack", "reply"]
    finally:
        agent.close()


def test_stream_email_yields_the_same_typed_events(tmp_path: Path) -> None:
    agent = _agent(tmp_path)
    try:
        events = list(agent.stream_email((CORPUS / "A05.eml").read_bytes()))
        assert events
        assert {event.type for event in events} >= {
            "email_received",
            "intent_classified",
            "policy_decided",
            "email_sent",
        }
    finally:
        agent.close()


def test_process_directory_returns_one_result_per_file(tmp_path: Path) -> None:
    agent = _agent(tmp_path)
    directory = tmp_path / "emails"
    directory.mkdir()
    for name in ("A01", "A05", "H01"):
        (directory / f"{name}.eml").write_bytes((CORPUS / f"{name}.eml").read_bytes())
    try:
        results = agent.process_directory(directory)
        assert [result.outcome for result in results] == ["auto_send", "auto_send", "quarantine"]
    finally:
        agent.close()
