"""Fake ``smtplib`` clients for the SMTP sender unit tests (D39)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import smtplib


@dataclass
class SentMail:
    sender: str
    recipients: list[str]
    raw: bytes


class FakeSMTP:
    def __init__(self, host: str = "", port: int = 0, **kwargs: Any) -> None:
        self.host = host
        self.port = port
        self.kwargs = kwargs
        self.ehlo_calls = 0
        self.login_args = None
        self.auth_calls = []
        self.started_tls = False
        self.sent = []
        self.quit_called = False
        self.noop_called = False
        self.login_error = None

    def ehlo(self) -> None:
        self.ehlo_calls += 1

    def starttls(self, context: Any = None) -> None:
        self.started_tls = context is not None

    def login(self, username: str, password: str) -> None:
        if self.login_error is not None:
            raise self.login_error
        self.login_args = (username, password)

    def auth(self, mechanism: str, authenticator: Any, initial_response_ok: bool = True) -> None:
        del initial_response_ok
        self.auth_calls.append((mechanism, authenticator()))

    def sendmail(self, sender: str, recipients: list[str], raw: bytes) -> None:
        self.sent.append(SentMail(sender=sender, recipients=list(recipients), raw=raw))

    def noop(self) -> None:
        self.noop_called = True

    def quit(self) -> None:
        self.quit_called = True


def factory_for(client: FakeSMTP) -> Any:
    def build(*args: Any, **kwargs: Any) -> FakeSMTP:
        client.host = args[0]
        client.port = args[1]
        client.kwargs = kwargs
        return client

    return build


def auth_error() -> Exception:
    return smtplib.SMTPAuthenticationError(535, b"bad credentials")
