"""Shared ``SenderPort`` contract (S1, S8)."""

from __future__ import annotations

from email import message_from_bytes, policy

from clinic_email_agent.application.ports.mail import OutgoingMessage
from tests.contract.conftest import MailContract


def _outgoing(**overrides: object) -> OutgoingMessage:
    payload: dict[str, object] = {
        "from_addr": "citas@ceibo-dental.example",
        "from_name": "Recepción — Clínica Dental Ceibo",
        "to": ["ana.torres@paciente.example"],
        "subject": "Sobre su cita",
        "body_text": "Estimado/a Ana:\n\nSu cita está confirmada.",
        "in_reply_to": "<origen@paciente.example>",
        "references": ["<origen@paciente.example>"],
    }
    payload.update(overrides)
    return OutgoingMessage(**payload)  # type: ignore[arg-type]


def test_send_returns_a_unique_clinic_message_id(mail_contract: MailContract) -> None:
    first = mail_contract.sender.send(_outgoing())
    second = mail_contract.sender.send(_outgoing(subject="Otra consulta"))
    assert first.message_id != second.message_id
    assert first.message_id.endswith("@ceibo-dental.example>")
    assert first.raw_sha256


def test_sender_health_is_reported(mail_contract: MailContract) -> None:
    health = mail_contract.sender.health()
    assert health.ok is True
    assert health.provider


def test_message_builder_round_trips_headers_and_threading(mail_contract: MailContract) -> None:
    receipt = mail_contract.sender.send(_outgoing())
    raw = _raw_for(mail_contract, receipt)
    if raw is None:
        return
    parsed = message_from_bytes(raw, policy=policy.default)
    assert parsed["From"].startswith("Recepción")
    assert "citas@ceibo-dental.example" in parsed["From"]
    assert parsed["To"] == "ana.torres@paciente.example"
    assert str(parsed["Subject"]).startswith("Re: Sobre su cita")
    assert parsed["In-Reply-To"] == "<origen@paciente.example>"
    assert parsed["References"] == "<origen@paciente.example>"


def _raw_for(mail_contract: MailContract, receipt: object) -> bytes | None:
    sent = getattr(mail_contract.sender, "sent", None)
    if not sent:
        return None
    entry = sent[-1]
    if isinstance(entry, tuple):
        return entry[1]
    return None
