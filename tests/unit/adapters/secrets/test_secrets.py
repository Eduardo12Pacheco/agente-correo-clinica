"""Tests for environment/keyring credentials and the OAuth token command (D40/T10)."""

from __future__ import annotations

import sys

import pytest

from clinic_email_agent.adapters.secrets.env_keyring import (
    CredentialProvider,
    OAuthTokenProvider,
    _split_command,
    keyring_available,
)
from clinic_email_agent.domain.errors import CredentialError


def test_env_credentials_take_precedence(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLINIC_MAIL_IMAP_PASSWORD", "env-imap")
    monkeypatch.setenv("CLINIC_MAIL_SMTP_PASSWORD", "env-smtp")
    provider = CredentialProvider()
    assert provider.get("sim", "imap") == "env-imap"
    assert provider.get("sim", "smtp") == "env-smtp"


def test_keyring_fallback_when_env_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("CLINIC_MAIL_IMAP_PASSWORD", "CLINIC_MAIL_SMTP_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    calls: list[tuple[str, str]] = []

    def fake_get(service: str, username: str) -> str:
        calls.append((service, username))
        return "keyring-secret"

    monkeypatch.setattr("keyring.get_password", fake_get)
    assert CredentialProvider().get("acc1", "imap") == "keyring-secret"
    assert calls == [("agente-correo-clinica", "acc1:imap")]


def test_missing_credentials_return_none(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("CLINIC_MAIL_IMAP_PASSWORD", "CLINIC_MAIL_SMTP_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr("keyring.get_password", lambda _service, _user: None)
    provider = CredentialProvider()
    assert provider.get("acc1", "imap") is None
    assert provider.get("acc1", "smtp") is None


def test_set_writes_only_to_the_keyring(monkeypatch: pytest.MonkeyPatch) -> None:
    stored: list[tuple[str, str, str]] = []
    monkeypatch.setattr(
        "keyring.set_password",
        lambda service, user, value: stored.append((service, user, value)),
    )
    CredentialProvider().set("acc1", "imap", "top-secret")
    assert stored == [("agente-correo-clinica", "acc1:imap", "top-secret")]


def test_set_fails_when_keyring_backend_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("keyring.get_keyring", object)
    monkeypatch.setattr(
        "keyring.set_password",
        lambda *_args: (_ for _ in ()).throw(RuntimeError("no backend")),
    )
    with pytest.raises(CredentialError):
        CredentialProvider().set("acc1", "imap", "x")


def test_keyring_available_detects_fail_and_null_backends(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FailKeyring:
        pass

    monkeypatch.setattr(FailKeyring, "__module__", "keyring.backends.fail")
    monkeypatch.setattr("keyring.get_keyring", FailKeyring)
    assert keyring_available() is False

    class GoodKeyring:
        pass

    monkeypatch.setattr(GoodKeyring, "__module__", "keyring.backends.secretstorage")
    monkeypatch.setattr("keyring.get_keyring", GoodKeyring)
    assert keyring_available() is True


def test_oauth_token_provider_returns_stdout() -> None:
    command = f"{sys.executable} -c \"print('token-abc')\""
    provider = OAuthTokenProvider(command)
    assert provider.token() == "token-abc"
    assert "token-abc" not in repr(provider)


def test_oauth_token_provider_requires_a_command() -> None:
    with pytest.raises(CredentialError):
        OAuthTokenProvider(None)


def test_oauth_token_provider_wraps_failures() -> None:
    provider = OAuthTokenProvider(f'{sys.executable} -c "raise SystemExit(2)"')
    with pytest.raises(CredentialError):
        provider.token()


def test_oauth_token_provider_rejects_empty_output() -> None:
    provider = OAuthTokenProvider(f"{sys.executable} -c \"print('')\"")
    with pytest.raises(CredentialError):
        provider.token()


def test_split_command_keeps_windows_paths_intact() -> None:
    command = r'"C:\Program Files\Python\python.exe" -c "print(1)"'
    assert _split_command(command, windows=True) == [
        r"C:\Program Files\Python\python.exe",
        "-c",
        "print(1)",
    ]


def test_split_command_keeps_posix_quoting() -> None:
    command = "/usr/bin/python3 -c 'print(\"a b\")'"
    assert _split_command(command, windows=False) == ["/usr/bin/python3", "-c", 'print("a b")']
