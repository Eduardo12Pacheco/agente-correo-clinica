"""SMTP sender: TLS, auth, headers, receipts and error mapping (D39, D40)."""

from __future__ import annotations

from datetime import datetime
from email import message_from_bytes, policy

import pytest
from tests.support.fake_smtp import FakeSMTP, auth_error, factory_for

from clinic_email_agent.adapters.mail.auth import xoauth2_string
from clinic_email_agent.adapters.mail.smtp import SmtpSender
from clinic_email_agent.application.ports.mail import OutgoingMessage
from clinic_email_agent.domain.clock import CLINIC_TZ, FixedClock
from clinic_email_agent.domain.errors import AuthFailed, ChannelDisabled

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=CLINIC_TZ)
MESSAGE = OutgoingMessage(
    from_addr="citas@ceibo-dental.example",
    from_name="Recepción — Clínica Dental Ceibo",
    to=["ana@paciente.example"],
    subject="Su cita",
    body_text="Confirmada",
    in_reply_to="<origen@paciente.example>",
    references=["<origen@paciente.example>"],
)


def _sender(client: FakeSMTP, **overrides: object) -> SmtpSender:
    defaults: dict[str, object] = {
        "account_id": "smtp",
        "host": "127.0.0.1",
        "port": 23465,
        "username": "citas@ceibo-dental.example",
        "password": "secret-canary-password",
        "clock": FixedClock(NOW),
        "smtp_factory": factory_for(client),
    }
    defaults.update(overrides)
    return SmtpSender(**defaults)  # type: ignore[arg-type]


def test_ssl_send_builds_rfc5322_and_returns_a_receipt() -> None:
    client = FakeSMTP()
    receipt = _sender(client).send(MESSAGE)
    assert client.kwargs["context"] is not None
    assert client.login_args == ("citas@ceibo-dental.example", "secret-canary-password")
    assert client.sent[0].recipients == ["ana@paciente.example"]
    parsed = message_from_bytes(client.sent[0].raw, policy=policy.default)
    assert str(parsed["Subject"]).startswith("Re: Su cita")
    assert parsed["In-Reply-To"] == "<origen@paciente.example>"
    assert receipt.message_id.endswith("@ceibo-dental.example>")
    assert receipt.raw_sha256
    assert client.quit_called is True


def test_starttls_path_upgrades_before_login() -> None:
    client = FakeSMTP()
    _sender(client, security="starttls").send(MESSAGE)
    assert client.started_tls is True


def test_xoauth2_auth_uses_the_base64_sasl_string() -> None:
    client = FakeSMTP()
    _sender(
        client,
        security="starttls",
        auth_mode="xoauth2",
        password=None,
        token_provider=lambda: "token-123",
    ).send(MESSAGE)
    assert client.auth_calls == [
        ("XOAUTH2", xoauth2_string("citas@ceibo-dental.example", "token-123"))
    ]


def test_authentication_error_becomes_auth_failed_without_the_password() -> None:
    client = FakeSMTP()
    client.login_error = auth_error()
    with pytest.raises(AuthFailed) as raised:
        _sender(client).send(MESSAGE)
    assert "secret-canary-password" not in str(raised.value)


def test_connection_error_becomes_channel_disabled() -> None:
    def failing_factory(*_args: object, **_kwargs: object) -> FakeSMTP:
        raise OSError("connection refused")

    sender = _sender(FakeSMTP(), smtp_factory=failing_factory)
    with pytest.raises(ChannelDisabled):
        sender.send(MESSAGE)


def test_health_reports_ok_and_failure() -> None:
    client = FakeSMTP()
    assert _sender(client).health().ok is True
    assert client.noop_called is True

    def failing_factory(*_args: object, **_kwargs: object) -> FakeSMTP:
        raise OSError("down")

    health = _sender(FakeSMTP(), smtp_factory=failing_factory).health()
    assert health.ok is False
    assert "OSError" in health.detail


def test_remote_plaintext_is_refused_before_connecting() -> None:
    sender = _sender(FakeSMTP(), host="smtp.example.com", security="none")
    with pytest.raises(ChannelDisabled):
        sender.send(MESSAGE)


def test_health_never_includes_credentials() -> None:
    client = FakeSMTP()
    detail = _sender(client).health().detail
    assert "secret-canary-password" not in detail
