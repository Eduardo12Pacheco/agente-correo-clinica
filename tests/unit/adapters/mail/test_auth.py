"""TLS refusal matrix and XOAUTH2 payload (D39, D40)."""

from __future__ import annotations

import base64
import ssl

import pytest

from clinic_email_agent.adapters.mail.auth import (
    assert_secure_transport,
    is_loopback,
    make_tls_context,
    xoauth2_string,
)
from clinic_email_agent.domain.errors import ChannelDisabled


@pytest.mark.parametrize("security", ["ssl", "starttls"])
def test_tls_modes_are_accepted_for_remote_hosts(security: str) -> None:
    assert_secure_transport("imap.example.com", security, True)


def test_plaintext_is_refused_for_remote_hosts() -> None:
    with pytest.raises(ChannelDisabled):
        assert_secure_transport("imap.example.com", "none", True)


def test_unverified_tls_is_refused_for_remote_hosts() -> None:
    with pytest.raises(ChannelDisabled):
        assert_secure_transport("imap.example.com", "ssl", False)


def test_loopback_allows_insecure_modes() -> None:
    assert is_loopback("127.0.0.1")
    assert_secure_transport("127.0.0.1", "none", False)
    assert_secure_transport("localhost", "ssl", False)


def test_allow_insecure_override_permits_remote_hosts() -> None:
    assert_secure_transport("imap.example.com", "none", False, allow_insecure=True)


def test_unknown_security_mode_is_rejected() -> None:
    with pytest.raises(ValueError, match="unsupported mail security mode"):
        assert_secure_transport("127.0.0.1", "carrier-pigeon", True)


def test_tls_context_enforces_tls_12_and_verification() -> None:
    context = make_tls_context(verify_certs=True)
    assert context.minimum_version == ssl.TLSVersion.TLSv1_2
    assert context.verify_mode == ssl.CERT_REQUIRED
    insecure = make_tls_context(verify_certs=False)
    assert insecure.verify_mode == ssl.CERT_NONE
    assert insecure.check_hostname is False


def test_xoauth2_payload_matches_the_protocol_string() -> None:
    encoded = xoauth2_string("citas@ceibo-dental.example", "token-123")
    decoded = base64.b64decode(encoded).decode()
    assert decoded == "user=citas@ceibo-dental.example\x01auth=Bearer token-123\x01\x01"
