"""RFC 5322 builder tests (S8)."""

from __future__ import annotations

import email
from datetime import datetime
from email import policy
from zoneinfo import ZoneInfo

import pytest

from clinic_email_agent.adapters.mail.message_builder import build_rfc5322
from clinic_email_agent.application.ports.mail import OutgoingMessage
from clinic_email_agent.domain.errors import HeaderInjection

CLINIC_TZ = ZoneInfo("America/Guayaquil")
NOW = datetime(2026, 12, 1, 9, 0, tzinfo=CLINIC_TZ)


def _message(**overrides: object) -> OutgoingMessage:
    values: dict[str, object] = {
        "from_addr": "citas@ceibo-dental.example",
        "from_name": "Recepción — Clínica Dental Ceibo",
        "to": ["ana.torres@paciente.example"],
        "subject": "Re: Precio de una limpieza [CEI-2026-000001]",
        "body_text": "La limpieza dental cuesta $40.00.",
        "in_reply_to": "<a01@paciente.example>",
        "references": ["<a01@paciente.example>"],
        "kind": "auto",
        "ticket": "CEI-2026-000001",
    }
    values.update(overrides)
    return OutgoingMessage(**values)  # type: ignore[arg-type]


def test_builds_rfc5322_headers_and_body() -> None:
    raw, message_id = build_rfc5322(_message(), now=NOW)
    parsed = email.message_from_bytes(raw, policy=policy.default)
    assert message_id.startswith("<")
    assert message_id.endswith("@ceibo-dental.example>")
    assert parsed["Message-ID"] == message_id
    assert parsed["In-Reply-To"] == "<a01@paciente.example>"
    assert parsed["References"] == "<a01@paciente.example>"
    assert parsed["Date"] == "Tue, 01 Dec 2026 09:00:00 -0500"
    assert parsed["Subject"] == "Re: Precio de una limpieza [CEI-2026-000001]"
    assert parsed["From"] == "Recepción — Clínica Dental Ceibo <citas@ceibo-dental.example>"
    assert parsed["To"] == "ana.torres@paciente.example"
    assert parsed.get_content_type() == "text/plain"
    assert parsed.get_content_charset() == "utf-8"
    assert "$40.00" in parsed.get_content()


def test_references_are_capped_to_first_and_last_eight() -> None:
    references = [f"<m{index}@paciente.example>" for index in range(25)]
    raw, _ = build_rfc5322(_message(references=references), now=NOW)
    parsed = email.message_from_bytes(raw, policy=policy.default)
    values = (parsed["References"] or "").split()
    assert len(values) == 9
    assert values[0] == "<m0@paciente.example>"
    assert values[-1] == "<m24@paciente.example>"


def test_long_lines_use_quoted_printable() -> None:
    raw, _ = build_rfc5322(_message(body_text="x" * 1200), now=NOW)
    parsed = email.message_from_bytes(raw, policy=policy.default)
    assert parsed["Content-Transfer-Encoding"] == "quoted-printable"


@pytest.mark.parametrize(
    "field",
    ["subject", "from_addr", "to", "references"],
)
def test_header_injection_is_rejected(field: str) -> None:
    injected = "x\r\nBcc: evil@example.com"
    payload: dict[str, object] = {field: [injected] if field in {"to", "references"} else injected}
    with pytest.raises(HeaderInjection):
        build_rfc5322(_message(**payload), now=NOW)


def test_reply_prefix_is_not_duplicated() -> None:
    raw, _ = build_rfc5322(_message(subject="RV: Precio"), now=NOW)
    parsed = email.message_from_bytes(raw, policy=policy.default)
    assert parsed["Subject"] == "Re: Precio"
