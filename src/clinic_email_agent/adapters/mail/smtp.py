"""SMTP sender with TLS, password and XOAUTH2 authentication (S4, D39, D40)."""

from __future__ import annotations

import hashlib
import smtplib
import ssl
from collections.abc import Callable
from typing import Any

from clinic_email_agent.adapters.mail.auth import (
    assert_secure_transport,
    make_tls_context,
    xoauth2_string,
)
from clinic_email_agent.adapters.mail.message_builder import build_rfc5322
from clinic_email_agent.application.ports.mail import (
    OutgoingMessage,
    SenderHealth,
    SendReceipt,
)
from clinic_email_agent.domain.clock import Clock
from clinic_email_agent.domain.errors import AuthFailed, ChannelDisabled


class SmtpSender:
    """``SenderPort`` over a generic SMTP/SMTPS server."""

    def __init__(  # noqa: PLR0913 - explicit connection contract
        self,
        *,
        account_id: str,
        host: str,
        port: int,
        username: str,
        clock: Clock,
        security: str = "ssl",
        password: str | None = None,
        token_provider: Callable[[], str] | None = None,
        auth_mode: str = "password",
        verify_certs: bool = True,
        allow_insecure: bool = False,
        timeout_s: float = 30.0,
        smtp_factory: Callable[..., Any] | None = None,
    ) -> None:
        self.account_id = account_id
        self._host = host
        self._port = port
        self._username = username
        self._clock = clock
        self._security = security
        self._password = password
        self._token_provider = token_provider
        self._auth_mode = auth_mode
        self._verify_certs = verify_certs
        self._allow_insecure = allow_insecure
        self._timeout_s = timeout_s
        self._smtp_factory = smtp_factory
        self._last_error: str | None = None

    def _open(self) -> Any:
        assert_secure_transport(
            self._host, self._security, self._verify_certs, allow_insecure=self._allow_insecure
        )
        context = make_tls_context(verify_certs=self._verify_certs)
        factory = self._smtp_factory
        if self._security == "ssl":
            if factory is not None:
                client = factory(self._host, self._port, context=context, timeout=self._timeout_s)
            else:
                client = smtplib.SMTP_SSL(
                    self._host, self._port, context=context, timeout=self._timeout_s
                )
        else:
            client = (
                factory(self._host, self._port, timeout=self._timeout_s)
                if factory is not None
                else smtplib.SMTP(self._host, self._port, timeout=self._timeout_s)
            )
            if self._security == "starttls":
                client.starttls(context=context)
        client.ehlo()
        if self._auth_mode == "xoauth2":
            if self._token_provider is None:
                raise AuthFailed("xoauth2 auth requires an OAuth token provider")
            token = self._token_provider()
            client.auth("XOAUTH2", lambda: xoauth2_string(self._username, token))
        elif self._username:
            client.login(self._username, self._password or "")
        return client

    def send(self, message: OutgoingMessage) -> SendReceipt:
        now = self._clock.now()
        raw, message_id = build_rfc5322(message, now=now)
        try:
            client = self._open()
        except smtplib.SMTPAuthenticationError as error:
            self._last_error = "auth_failed"
            raise AuthFailed(f"SMTP authentication failed for {self._username}") from error
        except (smtplib.SMTPException, OSError, ssl.SSLError) as error:
            self._last_error = type(error).__name__
            raise ChannelDisabled(f"cannot send through SMTP: {type(error).__name__}") from error
        try:
            client.sendmail(message.from_addr, [*message.to, *message.cc], raw)
        finally:
            client.quit()
        return SendReceipt(
            message_id=message_id,
            sent_at=now,
            raw_sha256=hashlib.sha256(raw).hexdigest(),
        )

    def health(self) -> SenderHealth:
        try:
            client = self._open()
        except Exception as error:
            return SenderHealth(
                ok=False, detail=f"unavailable ({type(error).__name__})", provider="smtp"
            )
        try:
            client.noop()
        finally:
            client.quit()
        return SenderHealth(ok=True, detail="smtp reachable", provider="smtp")


__all__ = ["SmtpSender"]
