"""Credential lookup: environment first, OS keyring second (D40)."""

from __future__ import annotations

import os
import shlex
import subprocess
from typing import Literal

import keyring

from clinic_email_agent.domain.errors import CredentialError
from clinic_email_agent.domain.policy.redaction import redact_text

_SERVICE = "agente-correo-clinica"
_ENV_NAMES: dict[str, str] = {
    "imap": "CLINIC_MAIL_IMAP_PASSWORD",
    "smtp": "CLINIC_MAIL_SMTP_PASSWORD",
}
_BAD_BACKENDS = ("keyring.backends.fail", "keyring.backends.null")
_OAUTH_TIMEOUT_S = 20.0


def keyring_available() -> bool:
    """Return whether the configured keyring backend can store secrets."""
    try:
        backend = keyring.get_keyring()
    except Exception:
        return False
    module = type(backend).__module__
    return not module.startswith(_BAD_BACKENDS)


class CredentialProvider:
    """Read write-only mail credentials from env or the OS keyring."""

    def get(self, account_id: str, kind: Literal["imap", "smtp"]) -> str | None:
        env_value = os.environ.get(_ENV_NAMES[kind])
        if env_value:
            return env_value
        try:
            value = keyring.get_password(_SERVICE, f"{account_id}:{kind}")
        except Exception:
            return None
        return value or None

    def set(self, account_id: str, kind: Literal["imap", "smtp"], value: str) -> None:
        if not keyring_available():
            raise CredentialError("the OS keyring is not available; credentials were not stored")
        try:
            keyring.set_password(_SERVICE, f"{account_id}:{kind}", value)
        except Exception as error:
            raise CredentialError(
                f"the OS keyring rejected the credential: {redact_text(str(error))}"
            ) from error


def _split_command(command: str, *, windows: bool = os.name == "nt") -> list[str]:
    """Split an operator-configured command into argv, without a shell.

    POSIX ``shlex`` treats backslashes as escapes, which mangles Windows paths
    such as ``C:\\Program Files\\...``; on Windows split in non-POSIX mode and
    strip the surrounding quotes it keeps on each token.
    """
    if not windows:
        return shlex.split(command)
    tokens = shlex.split(command, posix=False)
    return [
        token[1:-1] if len(token) > 1 and token[0] == token[-1] and token[0] in "\"'" else token
        for token in tokens
    ]


class OAuthTokenProvider:
    """Produce an XOAUTH2 access token from an external command (D40)."""

    def __init__(self, command: str | None, *, timeout_s: float = _OAUTH_TIMEOUT_S) -> None:
        if not command or not command.strip():
            raise CredentialError("CLINIC_MAIL_OAUTH_TOKEN_COMMAND is not configured")
        self._argv = _split_command(command)
        self._timeout_s = timeout_s

    def __repr__(self) -> str:
        return "OAuthTokenProvider(command=***)"

    def token(self) -> str:
        """Run the command and return its trimmed standard output."""
        try:
            completed = subprocess.run(  # noqa: S603 - argv is an operator setting, no shell
                self._argv,
                capture_output=True,
                text=True,
                timeout=self._timeout_s,
                check=True,
                shell=False,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise CredentialError(
                f"the OAuth token command failed: {redact_text(str(error))}"
            ) from error
        token = completed.stdout.strip()
        if not token:
            raise CredentialError("the OAuth token command produced an empty token")
        return token


__all__ = ["CredentialProvider", "OAuthTokenProvider", "keyring_available"]
