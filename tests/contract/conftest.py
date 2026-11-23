"""Backend fixtures shared by the mail port contract suites (S1)."""

from __future__ import annotations

import os
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from email.message import EmailMessage
from email.policy import SMTP
from pathlib import Path

import pytest

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.mail.memory import InMemoryMailbox, InMemorySender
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
from clinic_email_agent.application.ports.mail import MailboxPort, SenderPort
from clinic_email_agent.application.ports.repositories import AccountRecord
from clinic_email_agent.domain.clock import DEMO_NOW, FixedClock

DOCKER_ENABLED = os.environ.get("CLINIC_RUN_DOCKER_TESTS") == "1"


@dataclass
class MailContract:
    mailbox: MailboxPort
    sender: SenderPort
    deliver: Callable[[bytes], None]
    account_id: str


def _message(
    *, subject: str = "Consulta", body: str = "Hola", sender: str = "ana@paciente.example"
) -> bytes:
    message = EmailMessage(policy=SMTP)
    message["From"] = sender
    message["To"] = "citas@ceibo-dental.example"
    message["Subject"] = subject
    message["Date"] = "Tue, 01 Dec 2026 09:00:00 -0500"
    message["Message-ID"] = f"<{uuid.uuid4()}@paciente.example>"
    message.set_content(body)
    return message.as_bytes()


@pytest.fixture(params=["memory", "simulator", "imap"])
def mail_contract(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[MailContract]:
    backend = request.param
    clock = FixedClock(DEMO_NOW)
    if backend == "memory":
        mailbox = InMemoryMailbox(account_id="sim", clock=clock)
        sender = InMemorySender(clock=clock)
        mailbox.connect()
        yield MailContract(
            mailbox=mailbox,
            sender=sender,
            deliver=lambda raw: mailbox.deliver(raw),  # noqa: PLW0108 - adapts the return type
            account_id="sim",
        )
        return
    if backend == "simulator":
        settings = AgentSettings(home=tmp_path, llm_provider="fake", embed_provider="fake")
        settings.ensure_directories()
        engine = open_engine(settings.db_path)
        run_migrations(engine)
        sessions = session_factory(engine)
        accounts = SqlAccountRepo(sessions)
        messages = SqlMessageRepo(sessions)
        accounts.upsert(AccountRecord(id="sim", name="Simulador", kind="simulator"))
        raw_store = FilesystemRawStore(settings.raw_dir)
        mailbox = SimulatorMailbox(
            account_id="sim",
            messages=messages,
            accounts=accounts,
            raw_store=raw_store,
            clock=clock,
        )
        sender = SimulatorSender(
            messages=messages, raw_store=raw_store, clock=clock, clinic_account_id="sim"
        )
        mailbox.connect()
        try:
            yield MailContract(
                mailbox=mailbox,
                sender=sender,
                deliver=lambda raw: mailbox.deliver(raw),  # noqa: PLW0108 - adapts the return type
                account_id="sim",
            )
        finally:
            engine.dispose()
        return
    if not DOCKER_ENABLED:
        pytest.skip("set CLINIC_RUN_DOCKER_TESTS=1 to run the GreenMail contract tests")
    from tests.support.greenmail import greenmail_contract  # noqa: PLC0415

    yield from greenmail_contract(tmp_path, clock)


__all__ = ["MailContract", "_message", "mail_contract"]
