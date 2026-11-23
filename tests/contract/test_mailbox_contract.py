"""Shared ``MailboxPort`` contract (S1)."""

from __future__ import annotations

import threading
import time

from tests.contract.conftest import MailContract, _message


def test_fetch_new_returns_messages_with_increasing_uids(mail_contract: MailContract) -> None:
    mail_contract.deliver(_message(subject="Primero", body="uno"))
    mail_contract.deliver(_message(subject="Segundo", body="dos"))
    fetched = mail_contract.mailbox.fetch_new("INBOX", limit=10)
    assert [item.ref.uid for item in fetched] == sorted(item.ref.uid for item in fetched)
    assert len(fetched) == 2
    assert all(item.size == len(item.raw) > 0 for item in fetched)


def test_since_uid_filters_older_messages(mail_contract: MailContract) -> None:
    mail_contract.deliver(_message(subject="Uno", body="uno"))
    first = mail_contract.mailbox.fetch_new("INBOX", limit=10)[0]
    mail_contract.deliver(_message(subject="Dos", body="dos"))
    newer = mail_contract.mailbox.fetch_new("INBOX", since_uid=first.ref.uid, limit=10)
    assert [item.ref.uid for item in newer] == [first.ref.uid + 1]


def test_mark_seen_is_visible_on_the_next_fetch(mail_contract: MailContract) -> None:
    mail_contract.deliver(_message())
    item = mail_contract.mailbox.fetch_new("INBOX", limit=10)[0]
    mail_contract.mailbox.mark(item.ref, seen=True)
    refetched = mail_contract.mailbox.fetch_new("INBOX", limit=10)[0]
    assert "\\Seen" in refetched.flags


def test_move_returns_a_ref_in_the_destination_and_removes_it_from_the_source(
    mail_contract: MailContract,
) -> None:
    mail_contract.mailbox.ensure_folder("Procesados")
    mail_contract.deliver(_message())
    item = mail_contract.mailbox.fetch_new("INBOX", limit=10)[0]
    moved = mail_contract.mailbox.move(item.ref, "Procesados")
    assert moved.folder == "Procesados"
    assert moved.uid > 0
    assert mail_contract.mailbox.fetch_new("INBOX", limit=10) == []
    assert [entry.raw for entry in mail_contract.mailbox.fetch_new("Procesados", limit=10)] == [
        item.raw
    ]


def test_ensure_folder_is_idempotent(mail_contract: MailContract) -> None:
    mail_contract.mailbox.ensure_folder("Automaticos")
    mail_contract.mailbox.ensure_folder("Automaticos")
    assert isinstance(mail_contract.mailbox.capabilities().idle, bool)


def test_watch_times_out_on_silence_and_wakes_after_delivery(mail_contract: MailContract) -> None:
    mail_contract.mailbox.fetch_new("INBOX", limit=10)
    assert mail_contract.mailbox.watch("INBOX", timeout_s=0.05) == "timeout"
    result: dict[str, str] = {}

    def observe() -> None:
        result["signal"] = mail_contract.mailbox.watch("INBOX", timeout_s=5.0)

    watcher = threading.Thread(target=observe, daemon=True)
    watcher.start()
    time.sleep(0.25)
    mail_contract.deliver(_message())
    watcher.join(timeout=5.0)
    assert result.get("signal") == "new_mail"


def test_status_reports_the_connected_mode(mail_contract: MailContract) -> None:
    status = mail_contract.mailbox.status()
    assert status.account_id == mail_contract.account_id
    assert status.connected is True
    assert status.mode in {"memory", "simulator", "idle", "polling"}
