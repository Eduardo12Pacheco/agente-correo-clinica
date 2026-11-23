"""Mail adapter factory: simulator, loopback IMAP and the real-account flag."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.mail.factory import create_mailbox, create_sender
from clinic_email_agent.adapters.mail.imap import ImapMailbox
from clinic_email_agent.adapters.mail.simulator import SimulatorMailbox, SimulatorSender
from clinic_email_agent.adapters.mail.smtp import SmtpSender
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
from clinic_email_agent.application.ports.repositories import AccountRecord
from clinic_email_agent.domain.clock import CLINIC_TZ, FixedClock
from clinic_email_agent.domain.errors import ChannelDisabled

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=CLINIC_TZ)


class _Credentials:
    def get(self, account_id: str, kind: str) -> str:
        return f"{account_id}-{kind}-password"


def _env(
    tmp_path: Path,
) -> tuple[AgentSettings, SqlMessageRepo, SqlAccountRepo, FilesystemRawStore]:
    settings = AgentSettings(home=tmp_path, llm_provider="fake", embed_provider="fake")
    settings.ensure_directories()
    engine = open_engine(settings.db_path)
    run_migrations(engine)
    sessions = session_factory(engine)
    return (
        settings,
        SqlMessageRepo(sessions),
        SqlAccountRepo(sessions),
        FilesystemRawStore(settings.raw_dir),
    )


def _simulator() -> AccountRecord:
    return AccountRecord(id="sim", name="Simulador", kind="simulator")


def _imap(host: str = "127.0.0.1") -> AccountRecord:
    return AccountRecord(
        id="imap-local",
        name="GreenMail",
        kind="imap",
        imap_host=host,
        imap_port=23993,
        imap_security="ssl",
        smtp_host=host,
        smtp_port=23465,
        smtp_security="ssl",
        username="citas@ceibo-dental.example",
        verify_certs=False,
    )


def test_simulator_accounts_build_simulator_adapters(tmp_path: Path) -> None:
    settings, messages, accounts, raw = _env(tmp_path)
    clock = FixedClock(NOW)
    mailbox = create_mailbox(
        _simulator(), settings, clock=clock, messages=messages, accounts=accounts, raw_store=raw
    )
    sender = create_sender(
        _simulator(), settings, clock=clock, messages=messages, accounts=accounts, raw_store=raw
    )
    assert isinstance(mailbox, SimulatorMailbox)
    assert isinstance(sender, SimulatorSender)


def test_loopback_imap_is_allowed_without_the_real_flag(tmp_path: Path) -> None:
    settings, messages, accounts, raw = _env(tmp_path)
    account = _imap()
    mailbox = create_mailbox(
        account,
        settings,
        clock=FixedClock(NOW),
        messages=messages,
        accounts=accounts,
        raw_store=raw,
        credentials=_Credentials(),  # type: ignore[arg-type]
    )
    sender = create_sender(
        account,
        settings,
        clock=FixedClock(NOW),
        messages=messages,
        accounts=accounts,
        raw_store=raw,
        credentials=_Credentials(),  # type: ignore[arg-type]
    )
    assert isinstance(mailbox, ImapMailbox)
    assert isinstance(sender, SmtpSender)


def test_remote_imap_requires_the_real_account_flag(tmp_path: Path) -> None:
    settings, messages, accounts, raw = _env(tmp_path)
    with pytest.raises(ChannelDisabled):
        create_mailbox(
            _imap("imap.example.com"),
            settings,
            clock=FixedClock(NOW),
            messages=messages,
            accounts=accounts,
            raw_store=raw,
        )


def test_remote_imap_is_allowed_when_the_flag_is_on(tmp_path: Path) -> None:
    settings, messages, accounts, raw = _env(tmp_path)
    enabled = settings.model_copy(update={"mail_real_enabled": True})
    mailbox = create_mailbox(
        _imap("imap.example.com"),
        enabled,
        clock=FixedClock(NOW),
        messages=messages,
        accounts=accounts,
        raw_store=raw,
        credentials=_Credentials(),  # type: ignore[arg-type]
    )
    assert isinstance(mailbox, ImapMailbox)
