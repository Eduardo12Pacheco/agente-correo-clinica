"""Simulator sender stores replies in the patient and clinic mailboxes (T13)."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from clinic_email_agent.adapters.mail.simulator import SimulatorSender
from clinic_email_agent.adapters.persistence.db import (
    open_engine,
    run_migrations,
    session_factory,
)
from clinic_email_agent.adapters.persistence.rawstore import FilesystemRawStore
from clinic_email_agent.adapters.persistence.repositories import SqlMessageRepo
from clinic_email_agent.application.ports.mail import OutgoingMessage
from clinic_email_agent.domain.clock import FixedClock

CLINIC_TZ = ZoneInfo("America/Guayaquil")
NOW = datetime(2026, 12, 1, 9, 0, tzinfo=CLINIC_TZ)


def test_send_stores_outgoing_message_in_both_mailboxes(tmp_path) -> None:
    engine = open_engine(tmp_path / "clinic.sqlite")
    run_migrations(engine)
    messages = SqlMessageRepo(session_factory(engine))
    raw_store = FilesystemRawStore(tmp_path / "raw")
    sender = SimulatorSender(
        messages=messages,
        raw_store=raw_store,
        clock=FixedClock(NOW),
        clinic_account_id="sim",
    )
    receipt = sender.send(
        OutgoingMessage(
            from_addr="citas@ceibo-dental.example",
            to=["ana.torres@paciente.example"],
            subject="Re: Precio [CEI-2026-000001]",
            body_text="La limpieza cuesta $40.00.",
            kind="auto",
            ticket="CEI-2026-000001",
        )
    )
    assert receipt.raw_sha256
    assert raw_store.get(receipt.raw_sha256)
    rows = [messages.by_id(item_id) for item_id in _ids(messages)]
    patient_row = next(row for row in rows if row is not None and row.account_id != "sim")
    clinic_row = next(row for row in rows if row is not None and row.account_id == "sim")
    assert patient_row.folder == "INBOX"
    assert patient_row.direction == "out"
    assert patient_row.to == ["ana.torres@paciente.example"]
    assert clinic_row.folder == "Enviados"
    assert clinic_row.kind == "auto"


def _ids(messages: SqlMessageRepo) -> list[str]:
    from clinic_email_agent.adapters.persistence.models import MailMessageRow  # noqa: PLC0415

    with messages._sessions() as session:
        return [row.id for row in session.query(MailMessageRow).all()]
