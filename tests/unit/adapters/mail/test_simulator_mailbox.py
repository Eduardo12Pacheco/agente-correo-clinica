"""SQLite simulator mailbox: uids, folders, events and persistence (S2)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from clinic_email_agent.adapters.mail.simulator import SimulatorMailbox, SimulatorSender
from clinic_email_agent.adapters.persistence.db import (
    open_engine,
    run_migrations,
    session_factory,
)
from clinic_email_agent.adapters.persistence.rawstore import FilesystemRawStore
from clinic_email_agent.adapters.persistence.repositories import (
    SqlAccountRepo,
    SqlMessageRepo,
)
from clinic_email_agent.application.ports.mail import OutgoingMessage
from clinic_email_agent.application.ports.repositories import AccountRecord
from clinic_email_agent.domain.clock import CLINIC_TZ, FixedClock

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=CLINIC_TZ)


class Environment:
    def __init__(self, tmp_path: Path) -> None:
        self.engine = open_engine(tmp_path / "clinic.sqlite")
        run_migrations(self.engine)
        self.sessions = session_factory(self.engine)
        self.accounts = SqlAccountRepo(self.sessions)
        self.messages = SqlMessageRepo(self.sessions)
        self.accounts.upsert(AccountRecord(id="sim", name="Simulador", kind="simulator"))
        self.raw = FilesystemRawStore(tmp_path / "raw")
        self.clock = FixedClock(NOW)

    def mailbox(self, account_id: str = "sim") -> SimulatorMailbox:
        return SimulatorMailbox(
            account_id=account_id,
            messages=self.messages,
            accounts=self.accounts,
            raw_store=self.raw,
            clock=self.clock,
        )


def _raw(subject: str = "Hola") -> bytes:
    return (
        b"From: ana@paciente.example\r\n"
        b"To: citas@ceibo-dental.example\r\n"
        + f"Subject: {subject}\r\n".encode()
        + b"Message-ID: <"
        + subject.encode()
        + b"@paciente.example>\r\n\r\nHola\r\n"
    )


def test_deliver_persists_a_uid_that_survives_a_new_instance(tmp_path: Path) -> None:
    env = Environment(tmp_path)
    first = env.mailbox().deliver(_raw("uno"))
    second = env.mailbox().deliver(_raw("dos"))
    assert second.uid == first.uid + 1
    reopened = env.mailbox()
    fetched = reopened.fetch_new("INBOX", limit=10)
    assert [item.ref.uid for item in fetched] == [first.uid, second.uid]
    assert env.accounts.get_sync_state("sim", "__uid__:INBOX").last_uid == second.uid


def test_deliver_parses_headers_and_wakes_watchers(tmp_path: Path) -> None:
    env = Environment(tmp_path)
    mailbox = env.mailbox()
    mailbox.fetch_new("INBOX", limit=1)
    assert mailbox.watch("INBOX", timeout_s=0.01) == "timeout"
    mailbox.deliver(_raw("Aviso"))
    assert mailbox.watch("INBOX", timeout_s=1.0) == "new_mail"
    item = mailbox.fetch_new("INBOX", limit=10)[0]
    record = env.messages.by_uid("sim", item.ref.uid)
    assert record is not None
    assert record.from_addr == "ana@paciente.example"
    assert record.subject == "Aviso"
    assert record.message_id_header == "<Aviso@paciente.example>"


def test_move_allocates_a_new_uid_in_the_destination(tmp_path: Path) -> None:
    env = Environment(tmp_path)
    mailbox = env.mailbox()
    mailbox.ensure_folder("Procesados")
    ref = mailbox.deliver(_raw())
    moved = mailbox.move(ref, "Procesados")
    assert moved.folder == "Procesados"
    assert moved.uid > 0
    assert mailbox.fetch_new("INBOX", limit=10) == []
    assert mailbox.fetch_new("Procesados", limit=10)[0].raw == _raw()
    # Moving again to the same folder is idempotent.
    again = mailbox.move(moved, "Procesados")
    assert again.uid == moved.uid


def test_mark_seen_updates_the_persistent_flags(tmp_path: Path) -> None:
    env = Environment(tmp_path)
    mailbox = env.mailbox()
    ref = mailbox.deliver(_raw())
    mailbox.mark(ref, seen=True)
    assert "\\Seen" in mailbox.fetch_new("INBOX", limit=10)[0].flags


def test_sender_stores_uids_for_persona_and_clinic_folders(tmp_path: Path) -> None:
    env = Environment(tmp_path)
    sender = SimulatorSender(
        messages=env.messages,
        raw_store=env.raw,
        clock=env.clock,
        clinic_account_id="sim",
        accounts=env.accounts,
    )
    sender.send(
        OutgoingMessage(
            from_addr="citas@ceibo-dental.example",
            to=["ana@paciente.example"],
            subject="Re: Hola",
            body_text="Texto",
            kind="reply",
        )
    )
    persona = env.messages.list_folder("persona:ana@paciente.example", "INBOX", limit=10)
    clinic = env.messages.list_folder("sim", "Enviados", limit=10)
    assert persona[0].uid == 1
    assert clinic[0].uid == 1
