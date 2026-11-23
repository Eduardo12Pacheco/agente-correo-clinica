"""Transport security and SASL helpers shared by IMAP and SMTP (D39, D40)."""

from __future__ import annotations

import base64
import ssl

from clinic_email_agent.domain.errors import ChannelDisabled

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})
_SECURE_MODES = frozenset({"ssl", "starttls"})
_ALL_MODES = _SECURE_MODES | {"none"}


def is_loopback(host: str) -> bool:
    """Return whether ``host`` is a loopback name or address."""
    return host.strip().lower() in LOOPBACK_HOSTS


def make_tls_context(*, verify_certs: bool) -> ssl.SSLContext:
    """Build a TLS >= 1.2 context with certificate verification on by default."""
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    if not verify_certs:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    return context


def assert_secure_transport(
    host: str,
    security: str,
    verify_certs: bool,
    *,
    allow_insecure: bool = False,
) -> None:
    """Refuse plaintext or unverified TLS against a remote host (D39)."""
    if security not in _ALL_MODES:
        raise ValueError(f"unsupported mail security mode: {security}")
    if is_loopback(host) or allow_insecure:
        return
    if security == "none":
        raise ChannelDisabled(
            "plaintext mail transport is only allowed on loopback; "
            "set CLINIC_MAIL_ALLOW_INSECURE=true to override"
        )
    if not verify_certs:
        raise ChannelDisabled(
            "certificate verification cannot be disabled for a remote host; "
            "set CLINIC_MAIL_ALLOW_INSECURE=true to override"
        )


def xoauth2_string(user: str, token: str) -> str:
    """Build the base64 SASL XOAUTH2 payload used by Gmail and Microsoft (D40)."""
    payload = f"user={user}\x01auth=Bearer {token}\x01\x01"
    return base64.b64encode(payload.encode("utf-8")).decode("ascii")


__all__ = [
    "LOOPBACK_HOSTS",
    "assert_secure_transport",
    "is_loopback",
    "make_tls_context",
    "xoauth2_string",
]
