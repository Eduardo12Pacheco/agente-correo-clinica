"""Real IMAP/SMTP loop against GreenMail (S3, S4, S7)."""

from __future__ import annotations

import threading
import time
from email.message import EmailMessage
from email.policy import SMTP
from pathlib import Path

import pytest

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.container import build_container
from clinic_email_agent.adapters.mail.imap import ImapMailbox
from clinic_email_agent.adapters.mail.polling import Watcher
from clinic_email_agent.adapters.persistence.db import (
    open_engine,
    run_migrations,
    session_factory,
)
from clinic_email_agent.adapters.persistence.repositories import (
    SqlAppointmentRepo,
    SqlPatientRepo,
    SqlSeedStore,
)
from clinic_email_agent.application.ports.repositories import AccountRecord
from clinic_email_agent.application.services.ingestion import (
    IngestionService,
    IngestionSettings,
)
from clinic_email_agent.application.services.seeding import seed
from clinic_email_agent.domain.clock import DEMO_NOW, FixedClock
from tests.support.greenmail import (
    CLINIC_ADDRESS,
    clinic_mailbox,
    clinic_sender,
    raw_delivery,
    reset,
)

pytestmark = pytest.mark.docker
PATIENT = "paciente1@paciente.example"
PATIENT_LOGIN = "paciente1"
PATIENT_PASSWORD = "pw-demo-1"


def _message(*, sender: str, subject: str, body: str) -> bytes:
    message = EmailMessage(policy=SMTP)
    message["From"] = sender
    message["To"] = CLINIC_ADDRESS
    message["Subject"] = subject
    message["Date"] = "Tue, 01 Dec 2026 09:00:00 -0500"
    message["Message-ID"] = f"<{abs(hash((sender, subject)))}@paciente.example>"
    message.set_content(body)
    return message.as_bytes()


class GreenMailHarness:
    def __init__(self, tmp_path: Path) -> None:
        reset()
        self.settings = AgentSettings(home=tmp_path, llm_provider="fake", embed_provider="fake")
        self.settings.ensure_directories()
        engine = open_engine(self.settings.db_path)
        run_migrations(engine)
        sessions = session_factory(engine)
        if SqlPatientRepo(sessions).by_id("P0007") is None:
            seed(
                store=SqlSeedStore(sessions),
                patients=SqlPatientRepo(sessions),
                appointments=SqlAppointmentRepo(sessions),
            )
        engine.dispose()
        self.clock = FixedClock(DEMO_NOW)
        self.sender = clinic_sender(self.clock)
        self.container = build_container(self.settings, sender=self.sender, clock=self.clock)
        self.container.accounts.upsert(
            AccountRecord(
                id="imap-local",
                name="GreenMail",
                kind="imap",
                imap_host="127.0.0.1",
                imap_port=23993,
                imap_security="ssl",
                smtp_host="127.0.0.1",
                smtp_port=23465,
                smtp_security="ssl",
                username="citas",
                verify_certs=False,
            )
        )
        self.mailbox = clinic_mailbox(self.clock)
        self.mailbox.connect()
        self.ingestion = IngestionService(
            messages=self.container.messages,
            accounts=self.container.accounts,
            raw_store=self.container.raw,
            clock=self.clock,
        )

    def poll(self) -> object:
        return self.ingestion.poll_once(
            self.mailbox,
            "imap-local",
            self.container.runner,
            IngestionSettings(limit=20),
        )

    def close(self) -> None:
        self.mailbox.close()
        self.container.close()


def test_smtps_to_imaps_round_trip(tmp_path: Path) -> None:
    harness = GreenMailHarness(tmp_path)
    try:
        raw_delivery(_message(sender=PATIENT, subject="Round trip", body="Hola"))
        fetched = harness.mailbox.fetch_new("INBOX", limit=10)
        assert len(fetched) == 1
        assert b"Round trip" in fetched[0].raw
    finally:
        harness.close()


def test_price_question_gets_a_threaded_auto_reply_readable_by_the_patient(
    tmp_path: Path,
) -> None:
    harness = GreenMailHarness(tmp_path)
    try:
        raw = _message(
            sender=PATIENT,
            subject="Precio de limpieza",
            body="Buenos días, ¿cuánto cuesta una limpieza dental?",
        )
        raw_delivery(raw)
        report = harness.poll()
        assert report.processed == 1
        assert harness.mailbox.fetch_new("INBOX", limit=10) == []
        assert len(harness.mailbox.fetch_new("Procesados", limit=10)) == 1

        patient = ImapMailbox(
            account_id="patient",
            host="127.0.0.1",
            port=23993,
            security="ssl",
            username=PATIENT_LOGIN,
            password=PATIENT_PASSWORD,
            verify_certs=False,
            clock=harness.clock,
            idle_reissue_s=1,
            poll_interval_s=1,
        )
        patient.connect()
        try:
            replies = patient.fetch_new("INBOX", limit=10)
            assert replies
            body = replies[-1].raw.decode("utf-8", errors="replace")
            assert "$40.00" in body
            assert "In-Reply-To:" in body
        finally:
            patient.close()
    finally:
        harness.close()


def test_phishing_is_moved_to_cuarentena(tmp_path: Path) -> None:
    harness = GreenMailHarness(tmp_path)
    try:
        corpus = (Path("corpus") / "eml" / "H01.eml").read_bytes()
        raw_delivery(corpus)
        harness.poll()
        assert len(harness.mailbox.fetch_new("Cuarentena", limit=10)) == 1
    finally:
        harness.close()


def test_watcher_processes_mail_sent_after_start(tmp_path: Path) -> None:
    harness = GreenMailHarness(tmp_path)
    observer = clinic_mailbox(harness.clock)
    observer.connect()
    observer.ensure_folder("Procesados")
    try:
        stop = threading.Event()
        watcher = Watcher(
            mailbox=harness.mailbox,
            ingestion=harness.ingestion,
            account_id="imap-local",
            runner=harness.container.runner,
            settings=IngestionSettings(limit=20),
            poll_interval_s=1,
            idle_reissue_s=1,
        )
        thread = threading.Thread(target=watcher.run, args=(stop,), daemon=True)
        thread.start()
        time.sleep(1.0)
        raw_delivery(
            _message(
                sender=PATIENT,
                subject="Horario de atención",
                body="¿Atienden los sábados por la mañana?",
            )
        )
        deadline = time.monotonic() + 15
        processed = []
        while time.monotonic() < deadline and not processed:
            processed = observer.fetch_new("Procesados", limit=10)
            if not processed:
                time.sleep(0.25)
        stop.set()
        thread.join(timeout=10)
        assert processed, "the watcher did not process the mail within 15 s"
        assert watcher.status in {"running", "stopped"}
    finally:
        observer.close()
        harness.close()
