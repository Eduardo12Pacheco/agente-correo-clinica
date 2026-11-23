"""IMAP adapter: TLS, search, IDLE, moves, fallbacks and redaction (D39)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest
from imapclient.exceptions import IMAPClientAbortError, LoginError
from tests.support.fake_imap import AbortingFakeClient, FakeIMAPClient

from clinic_email_agent.adapters.mail.auth import xoauth2_string
from clinic_email_agent.adapters.mail.imap import ImapMailbox
from clinic_email_agent.domain.clock import CLINIC_TZ, FixedClock
from clinic_email_agent.domain.errors import AuthFailed, ChannelDisabled

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=CLINIC_TZ)


class _FixedRng:
    def __init__(self, *_args: object, **_kwargs: object) -> None:
        pass

    def random(self) -> float:
        return 0.0


def _mailbox(factory: Any = FakeIMAPClient, **overrides: Any) -> ImapMailbox:
    defaults: dict[str, Any] = {
        "account_id": "imap-local",
        "host": "127.0.0.1",
        "port": 23993,
        "username": "citas@ceibo-dental.example",
        "password": "secret-canary-password",
        "clock": FixedClock(NOW),
        "client_factory": factory,
        "sleep": lambda _seconds: None,
    }
    defaults.update(overrides)
    return ImapMailbox(**defaults)


def test_ssl_connect_builds_a_tls_context_and_logs_in() -> None:
    mailbox = _mailbox()
    mailbox.connect()
    client = mailbox._client
    assert client.kwargs["ssl"] is True
    assert client.kwargs["ssl_context"] is not None
    assert client.logged_in == ("citas@ceibo-dental.example", "secret-canary-password")
    assert mailbox.status().connected is True


def test_starttls_connects_then_upgrades() -> None:
    mailbox = _mailbox(security="starttls")
    mailbox.connect()
    assert mailbox._client.started_tls is True
    assert mailbox._client.kwargs["ssl"] is False


def test_login_failure_becomes_auth_failed_without_the_password() -> None:
    mailbox = _mailbox(password="wrong")
    with pytest.raises(AuthFailed) as raised:
        mailbox.connect()
    assert "secret-canary-password" not in str(raised.value)
    assert mailbox.status().last_error == "auth_failed"


def test_xoauth2_login_path_uses_the_token_provider() -> None:
    mailbox = _mailbox(
        auth_mode="xoauth2",
        password=None,
        token_provider=lambda: "token-123",
    )
    mailbox.connect()
    assert mailbox._client.oauth == ("citas@ceibo-dental.example", "token-123")
    assert xoauth2_string("u", "t")


def test_fetch_new_filters_uids_and_decodes_metadata() -> None:
    client = FakeIMAPClient()
    client.add_message(b"From: a@b.c\n\nHola", uid=5)
    client.add_message(b"From: a@b.c\n\nDos", uid=6)
    mailbox = _mailbox(client_factory=lambda *args, **kwargs: client)
    fetched = mailbox.fetch_new("INBOX", since_uid=5, limit=10)
    assert [item.ref.uid for item in fetched] == [6]
    assert fetched[0].raw.endswith(b"Dos")
    assert fetched[0].ref.uidvalidity == 1
    assert client.search_criteria[-1] == ["UID", "6:*"]
    assert fetched[0].internal_date.tzinfo is not None


def test_oversized_message_is_skipped_without_fetching_the_body() -> None:
    client = FakeIMAPClient()
    client.add_message(b"x" * 2000)
    mailbox = _mailbox(client_factory=lambda *args, **kwargs: client, max_message_bytes=1024)
    item = mailbox.fetch_new("INBOX", limit=10)[0]
    assert item.raw == b""
    assert "\\Oversized" in item.flags
    assert all("BODY.PEEK[]" not in data for _uids, data in client.fetch_calls)


def test_mark_seen_and_answered_uses_the_selected_folder() -> None:
    client = FakeIMAPClient()
    uid = client.add_message(b"From: a@b.c\n\nHola")
    mailbox = _mailbox(client_factory=lambda *args, **kwargs: client)
    item = mailbox.fetch_new("INBOX", limit=10)[0]
    mailbox.mark(item.ref, seen=True, answered=True)
    assert {"\\Seen", "\\Answered"} <= client.folders["INBOX"][uid].flags


def test_move_uses_move_with_copyuid_and_updates_uidvalidity() -> None:
    client = FakeIMAPClient()
    client.add_message(b"From: a@b.c\n\nHola", uid=4)
    mailbox = _mailbox(client_factory=lambda *args, **kwargs: client)
    item = mailbox.fetch_new("INBOX", limit=10)[0]
    moved = mailbox.move(item.ref, "Procesados")
    assert client.moved == [([4], "Procesados")]
    assert moved.folder == "Procesados"
    assert moved.uid == 7
    assert "INBOX" not in client.folders or 4 not in client.folders["INBOX"]


def test_move_falls_back_to_copy_delete_expunge_without_move_capability() -> None:
    client = FakeIMAPClient()
    client.capabilities.discard("MOVE")
    client.add_message(b"From: a@b.c\n\nHola", uid=4)
    mailbox = _mailbox(client_factory=lambda *args, **kwargs: client)
    item = mailbox.fetch_new("INBOX", limit=10)[0]
    moved = mailbox.move(item.ref, "Procesados")
    assert client.copied == [([4], "Procesados")]
    assert client.expunged == [[4]]
    assert 4 not in client.folders["INBOX"]
    assert moved.uid == 9


def test_move_without_uidplus_uses_plain_expunge() -> None:
    client = FakeIMAPClient()
    client.capabilities.discard("MOVE")
    client.capabilities.discard("UIDPLUS")
    client.add_message(b"From: a@b.c\n\nHola", uid=4)
    mailbox = _mailbox(client_factory=lambda *args, **kwargs: client)
    item = mailbox.fetch_new("INBOX", limit=10)[0]
    mailbox.move(item.ref, "Procesados")
    assert client.expunged == [[]]


def test_idle_returns_timeout_on_silence_and_new_mail_on_exists() -> None:
    client = FakeIMAPClient()
    mailbox = _mailbox(client_factory=lambda *args, **kwargs: client)
    mailbox.connect()
    assert mailbox.watch("INBOX", timeout_s=0.1) == "timeout"
    client.idle_responses = [(b"1 EXISTS", b"")]
    assert mailbox.watch("INBOX", timeout_s=0.1) == "new_mail"
    assert client.idle_calls == 2


def test_polling_fallback_sleeps_and_times_out() -> None:
    sleeps: list[float] = []
    client = FakeIMAPClient()
    client.capabilities.discard("IDLE")
    mailbox = _mailbox(
        client_factory=lambda *args, **kwargs: client,
        sleep=sleeps.append,
        poll_interval_s=5,
    )
    mailbox.connect()
    assert mailbox.watch("INBOX", timeout_s=10) == "timeout"
    assert sleeps == [5.0]


def test_idle_abort_reconnects_with_backoff_sequence() -> None:
    created: list[FakeIMAPClient] = []
    sleeps: list[float] = []

    def factory(*args: Any, **kwargs: Any) -> FakeIMAPClient:
        client = AbortingFakeClient(*args, **kwargs)
        created.append(client)
        return client

    mailbox = _mailbox(client_factory=factory, sleep=sleeps.append, rng=_FixedRng())
    with pytest.raises(IMAPClientAbortError):
        mailbox.watch("INBOX", timeout_s=0.1)
    assert sleeps == [1.0, 2.0, 4.0]
    assert len(created) == 4


def test_ensure_folder_is_idempotent() -> None:
    client = FakeIMAPClient()
    mailbox = _mailbox(client_factory=lambda *args, **kwargs: client)
    mailbox.ensure_folder("Procesados")
    mailbox.ensure_folder("Procesados")
    assert "Procesados" in client.folders


def test_remove_missing_flag_is_a_noop() -> None:
    client = FakeIMAPClient()
    uid = client.add_message(b"From: a@b.c\n\nHola")
    mailbox = _mailbox(client_factory=lambda *args, **kwargs: client)
    item = mailbox.fetch_new("INBOX", limit=10)[0]
    mailbox.mark(item.ref, flagged=False)
    assert "\\Flagged" not in client.folders["INBOX"][uid].flags


def test_remote_insecure_transport_is_refused_before_connecting() -> None:
    mailbox = _mailbox(host="imap.example.com", security="none")
    with pytest.raises(ChannelDisabled):
        mailbox.connect()


def test_login_error_does_not_leak_the_password_in_status() -> None:
    client = FakeIMAPClient()

    def factory(*args: Any, **kwargs: Any) -> FakeIMAPClient:
        client.login = lambda *_a: (_ for _ in ()).throw(LoginError("canary"))
        return client

    mailbox = _mailbox(client_factory=factory)
    with pytest.raises(AuthFailed):
        mailbox.connect()
    assert mailbox.status().last_error == "auth_failed"
