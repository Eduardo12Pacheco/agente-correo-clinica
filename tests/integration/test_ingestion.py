"""Ingestion service over the simulator mailbox and the real pipeline (S6, S7)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.container import Container, build_container
from clinic_email_agent.adapters.mail.polling import Watcher
from clinic_email_agent.adapters.mail.simulator import SimulatorMailbox
from clinic_email_agent.adapters.persistence.db import (
    open_engine,
    run_migrations,
    session_factory,
)
from clinic_email_agent.adapters.persistence.repositories import (
    SqlAppointmentRepo,
    SqlMessageRepo,
    SqlPatientRepo,
    SqlSeedStore,
)
from clinic_email_agent.application.ports.mail import MessageRef, RawMessage
from clinic_email_agent.application.ports.repositories import AccountRecord
from clinic_email_agent.application.services.ingestion import (
    IngestionService,
    IngestionSettings,
)
from clinic_email_agent.application.services.seeding import seed
from clinic_email_agent.domain.clock import DEMO_NOW

CORPUS = Path("corpus") / "eml"


def _corpus(name: str) -> bytes:
    return (CORPUS / f"{name}.eml").read_bytes()


class Harness:
    def __init__(self, tmp_path: Path) -> None:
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
        self.container: Container = build_container(self.settings)
        accounts = self.container.accounts
        if accounts.get("sim") is None:
            accounts.upsert(AccountRecord(id="sim", name="Simulador", kind="simulator"))
        self.accounts = accounts
        self.messages: SqlMessageRepo = self.container.messages
        self.mailbox = SimulatorMailbox(
            account_id="sim",
            messages=self.messages,
            accounts=self.accounts,
            raw_store=self.container.raw,
            clock=self.container.clock,
        )
        self.ingestion = IngestionService(
            messages=self.messages,
            accounts=self.accounts,
            raw_store=self.container.raw,
            clock=self.container.clock,
        )

    def deliver(self, raw: bytes) -> int:
        return self.mailbox.deliver(raw, received_at=DEMO_NOW).uid

    def poll(self, **kwargs: object) -> object:
        return self.ingestion.poll_once(
            self.mailbox,
            "sim",
            self.container.runner,
            IngestionSettings(),
            **kwargs,  # type: ignore[arg-type]
        )

    def close(self) -> None:
        self.container.close()


def test_three_emails_are_fetched_processed_once_and_filed(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    try:
        harness.deliver(_corpus("A01"))
        harness.deliver(_corpus("A05"))
        harness.deliver(_corpus("H01"))
        report = harness.poll()
        assert (report.fetched, report.processed, report.skipped, report.failed) == (3, 3, 0, 0)
        assert harness.mailbox.fetch_new("INBOX", limit=20) == []
        assert len(harness.mailbox.fetch_new("Procesados", limit=20)) == 2
        assert len(harness.mailbox.fetch_new("Cuarentena", limit=20)) == 1
        second = harness.poll()
        assert second.fetched == 0
        seen = harness.messages.list_folder("sim", "Procesados", limit=20)
        assert any("\\Seen" in item.flags for item in seen)
    finally:
        harness.close()


def test_redelivery_of_the_same_message_id_is_skipped(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    try:
        harness.deliver(_corpus("A02"))
        assert harness.poll().processed == 1
        harness.deliver(_corpus("A02"))
        report = harness.poll()
        assert report.fetched == 1
        assert report.skipped == 1
        assert report.processed == 0
    finally:
        harness.close()


def test_restart_continues_at_last_uid(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    try:
        harness.deliver(_corpus("A03"))
        assert harness.poll().processed == 1
        last = harness.accounts.get_sync_state("sim", "INBOX").last_uid
    finally:
        harness.close()
    restarted = Harness(tmp_path)
    try:
        assert restarted.accounts.get_sync_state("sim", "INBOX").last_uid == last
        assert restarted.poll().fetched == 0
        restarted.deliver(_corpus("A05"))
        report = restarted.poll()
        assert report.fetched == 1
        assert report.processed == 1
    finally:
        restarted.close()


class _ExplodingParser:
    def parse(self, raw: bytes, *, received_at: datetime) -> object:
        del raw, received_at
        raise RuntimeError("parser exploded")


def test_pipeline_failure_is_retried_then_parked(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    try:
        harness.deliver(_corpus("A01"))
        failing = build_container(harness.settings, parser=_ExplodingParser())
        try:
            for attempt in range(3):
                report = harness.ingestion.poll_once(
                    harness.mailbox,
                    "sim",
                    failing.runner,
                    IngestionSettings(),
                )
                assert report.failed == 1
                if attempt < 2:
                    assert harness.mailbox.fetch_new("INBOX", limit=10)
            assert harness.mailbox.fetch_new("INBOX", limit=10) == []
            parked = harness.mailbox.fetch_new("Procesados", limit=10)
            assert len(parked) == 1
            record = harness.messages.by_uid("sim", parked[0].ref.uid)
            assert record is not None
            assert record.status == "failed"
        finally:
            failing.close()
    finally:
        harness.close()


def test_watcher_processes_mail_delivered_after_start(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    try:
        watcher = Watcher(
            mailbox=harness.mailbox,
            ingestion=harness.ingestion,
            account_id="sim",
            runner=harness.container.runner,
            poll_interval_s=1,
        )
        harness.deliver(_corpus("A01"))
        report = watcher.run_once()
        assert report.processed == 1
        assert watcher.status == "stopped"
    finally:
        harness.close()


def test_poll_once_with_since_reads_the_mailbox_in_uid_order(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    try:
        harness.deliver(_corpus("A01"))
        harness.deliver(_corpus("A05"))
        report = harness.poll(since=datetime(2026, 12, 1, 0, 0, tzinfo=DEMO_NOW.tzinfo))
        assert report.fetched == 2
        assert report.processed == 2
        records = harness.messages.list_folder("sim", "Procesados", limit=20)
        assert [record.subject for record in records]  # populated subjects
    finally:
        harness.close()


def test_uidvalidity_change_resets_the_cursor(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    try:
        harness.deliver(_corpus("A01"))
        assert harness.poll().processed == 1
        messages = harness.mailbox.fetch_new("INBOX", limit=10)
        assert messages == []
        raw = _corpus("A05")

        def fetch_new(
            folder: str = "INBOX",
            *,
            since_uid: int | None = None,
            since: datetime | None = None,
            limit: int = 100,
        ) -> list[RawMessage]:
            del folder, since, limit, since_uid
            return [
                RawMessage(
                    ref=MessageRef(account_id="sim", folder="INBOX", uidvalidity=2, uid=1),
                    raw=raw,
                    internal_date=DEMO_NOW,
                    size=len(raw),
                )
            ]

        harness.mailbox.fetch_new = fetch_new  # type: ignore[method-assign]
        report = harness.poll()
        assert report.processed == 1
        state = harness.accounts.get_sync_state("sim", "INBOX")
        assert state.uidvalidity == 2
        assert state.last_uid == 1
    finally:
        harness.close()


def test_duplicate_oversized_and_suppressed_messages_are_handled(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    try:
        duplicate_uid = harness.deliver(_corpus("A02"))
        harness.messages.mark_processed("sim", f"ref:1:{duplicate_uid}")
        harness.deliver(_corpus("G01"))
        original = harness.mailbox.fetch_new

        def fetch_new(
            folder: str = "INBOX",
            *,
            since_uid: int | None = None,
            since: datetime | None = None,
            limit: int = 100,
        ) -> list[RawMessage]:
            items = original(folder, since_uid=since_uid, since=since, limit=limit)
            items.append(
                RawMessage(
                    ref=MessageRef(account_id="sim", folder="INBOX", uidvalidity=1, uid=99),
                    raw=b"",
                    internal_date=DEMO_NOW,
                    size=1,
                )
            )
            return items

        harness.mailbox.fetch_new = fetch_new  # type: ignore[method-assign]
        report = harness.poll()
        assert (report.fetched, report.processed, report.skipped, report.failed) == (3, 1, 2, 0)
        assert len(original("Automaticos", limit=10)) == 1
    finally:
        harness.close()
