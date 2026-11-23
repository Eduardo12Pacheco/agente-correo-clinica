"""Build mail adapters from a persisted account without storing secrets (S4, D40)."""

from __future__ import annotations

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.mail.auth import is_loopback
from clinic_email_agent.adapters.mail.imap import ImapMailbox
from clinic_email_agent.adapters.mail.simulator import SimulatorMailbox, SimulatorSender
from clinic_email_agent.adapters.mail.smtp import SmtpSender
from clinic_email_agent.adapters.persistence.rawstore import FilesystemRawStore
from clinic_email_agent.adapters.persistence.repositories import (
    SqlAccountRepo,
    SqlMessageRepo,
)
from clinic_email_agent.adapters.secrets.env_keyring import (
    CredentialProvider,
    OAuthTokenProvider,
)
from clinic_email_agent.application.ports.mail import MailboxPort, SenderPort
from clinic_email_agent.application.ports.repositories import AccountRecord
from clinic_email_agent.domain.clock import Clock
from clinic_email_agent.domain.errors import ChannelDisabled

_DEFAULT_IMAP_PORT = 993
_DEFAULT_SMTP_PORT = 465


def _require_real(account: AccountRecord, settings: AgentSettings) -> None:
    if account.kind != "imap":
        return
    host = account.imap_host or ""
    allowed = settings.mail_real_enabled or is_loopback(host)
    if not allowed:
        raise ChannelDisabled("real mail accounts are disabled; set CLINIC_MAIL_REAL_ENABLED=true")


def _token_provider(settings: AgentSettings) -> OAuthTokenProvider | None:
    command = settings.mail_oauth_token_command
    if not command:
        return None
    return OAuthTokenProvider(command)


def create_mailbox(  # noqa: PLR0913 - the plan fixes this factory shape
    account: AccountRecord,
    settings: AgentSettings,
    *,
    clock: Clock,
    messages: SqlMessageRepo,
    accounts: SqlAccountRepo,
    raw_store: FilesystemRawStore,
    credentials: CredentialProvider | None = None,
) -> MailboxPort:
    """Return the read adapter for ``account`` (simulator or IMAP)."""
    if account.kind == "simulator":
        return SimulatorMailbox(
            account_id=account.id,
            messages=messages,
            accounts=accounts,
            raw_store=raw_store,
            clock=clock,
        )
    _require_real(account, settings)
    provider = credentials or CredentialProvider()
    token = _token_provider(settings)
    return ImapMailbox(
        account_id=account.id,
        host=account.imap_host or "",
        port=account.imap_port or _DEFAULT_IMAP_PORT,
        security=account.imap_security or "ssl",
        username=account.username or "",
        password=provider.get(account.id, "imap"),
        token_provider=token.token if token is not None else None,
        auth_mode=account.auth_mode,
        verify_certs=account.verify_certs,
        allow_insecure=settings.mail_allow_insecure,
        max_message_bytes=settings.max_message_bytes,
        idle_reissue_s=settings.idle_reissue_s,
        poll_interval_s=settings.poll_interval_s,
        backoff_max_s=settings.poll_backoff_max_s,
        clock=clock,
    )


def create_sender(  # noqa: PLR0913 - the plan fixes this factory shape
    account: AccountRecord,
    settings: AgentSettings,
    *,
    clock: Clock,
    messages: SqlMessageRepo,
    accounts: SqlAccountRepo,
    raw_store: FilesystemRawStore,
    credentials: CredentialProvider | None = None,
) -> SenderPort:
    """Return the write adapter for ``account`` (simulator or SMTP)."""
    if account.kind == "simulator":
        return SimulatorSender(
            messages=messages,
            raw_store=raw_store,
            clock=clock,
            clinic_account_id=account.id,
            accounts=accounts,
        )
    _require_real(account, settings)
    provider = credentials or CredentialProvider()
    token = _token_provider(settings)
    return SmtpSender(
        account_id=account.id,
        host=account.smtp_host or "",
        port=account.smtp_port or _DEFAULT_SMTP_PORT,
        security=account.smtp_security or "ssl",
        username=account.username or "",
        password=provider.get(account.id, "smtp"),
        token_provider=token.token if token is not None else None,
        auth_mode=account.auth_mode,
        verify_certs=account.verify_certs,
        allow_insecure=settings.mail_allow_insecure,
        clock=clock,
    )


__all__ = ["create_mailbox", "create_sender"]
