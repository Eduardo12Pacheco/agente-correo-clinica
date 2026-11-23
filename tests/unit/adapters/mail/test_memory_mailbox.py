"""In-memory mailbox behaviour used by the contract suite (S1)."""

from __future__ import annotations

from datetime import datetime

from clinic_email_agent.adapters.mail.memory import InMemoryMailbox, InMemorySender
from clinic_email_agent.application.ports.mail import OutgoingMessage
from clinic_email_agent.domain.clock import CLINIC_TZ

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=CLINIC_TZ)


def test_deliver_assigns_increasing_uids_and_wakes_watchers() -> None:
    mailbox = InMemoryMailbox(account_id="mem", clock=None)
    first = mailbox.deliver(b"From: a@b.c\n\nHola", internal_date=NOW)
    second = mailbox.deliver(b"From: a@b.c\n\nAdios", internal_date=NOW)
    assert second.uid == first.uid + 1
    assert mailbox.watch("INBOX", timeout_s=0) == "new_mail"
    assert mailbox.watch("INBOX", timeout_s=0) == "timeout"


def test_since_filter_and_unseen_marking() -> None:
    mailbox = InMemoryMailbox(account_id="mem")
    mailbox.deliver(b"From: a@b.c\n\nHola")
    assert mailbox.fetch_new("INBOX", limit=10)[0].flags == frozenset()
    mailbox.mark(mailbox.fetch_new("INBOX", limit=10)[0].ref, seen=True, answered=True)
    flags = mailbox.fetch_new("INBOX", limit=10)[0].flags
    assert {"\\Seen", "\\Answered"} <= flags
    assert mailbox.fetch_new("INBOX", since_uid=99) == []


def test_sender_builds_rfc5322_and_records_the_raw_message() -> None:
    sender = InMemorySender()
    receipt = sender.send(
        OutgoingMessage(
            from_addr="citas@ceibo-dental.example",
            to=["ana@paciente.example"],
            subject="Hola",
            body_text="Texto",
        )
    )
    assert receipt.message_id.startswith("<")
    assert receipt.message_id.endswith("@ceibo-dental.example>")
    assert len(sender.sent) == 1
    assert b"Subject: Hola" in sender.sent[0][1]
