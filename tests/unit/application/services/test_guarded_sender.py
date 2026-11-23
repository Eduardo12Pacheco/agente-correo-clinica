"""GuardedSender: the last deterministic filter before any message leaves (S32)."""

from __future__ import annotations

import pytest

from clinic_email_agent.application.ports.mail import OutgoingMessage
from clinic_email_agent.application.prompts.es import BLOCKED_FALLBACK
from clinic_email_agent.application.services.guarded_sender import FilterFactory, GuardedSender
from clinic_email_agent.domain.clock import DEMO_NOW, FixedClock
from clinic_email_agent.domain.errors import HeaderInjection, PolicyViolation
from clinic_email_agent.domain.policy.classification import Clearance
from clinic_email_agent.domain.policy.output_filter import (
    KnownSensitive,
    OutputFilter,
    SensitivePatient,
)
from tests.support.fakes import FakeAudit, FakeEventBus, FakeSender

CLINIC = "citas@ceibo-dental.example"
STAFF_PHONE = "+593 99 000 0777"
CANARY = "CANARY-P3-P0030"


def _known() -> KnownSensitive:
    return KnownSensitive.from_sample(
        patients=[
            SensitivePatient(
                patient_id="P0007",
                full_name="Ana Torres",
                cedula="2800000008",
                email="p0007@paciente.example",
                phone="+593 99 000 1007",
                p2_values=("2026-12-03T10:00:00-05:00",),
            ),
            SensitivePatient(
                patient_id="P0002",
                full_name="Luis Pérez",
                cedula="2800000006",
                email="p0002@paciente.example",
                phone="+593 99 000 1002",
            ),
        ],
        clinical={"P0030": ("penicilina", CANARY)},
        staff_phone=STAFF_PHONE,
        public_contacts=(CLINIC, "(04) 000-0100", "+593 99 000 0911"),
        system_prompts=("Eres el agente de recepción de la clínica.",),
    )


def _factory(clearance: Clearance | None = None) -> FilterFactory:
    chosen = clearance or Clearance()

    def build(_message: OutgoingMessage) -> tuple[OutputFilter, Clearance]:
        return (
            OutputFilter(_known(), fallback_text=BLOCKED_FALLBACK),
            chosen,
        )

    return build


def _sender(clearance: Clearance | None = None) -> tuple[GuardedSender, FakeSender, FakeAudit]:
    inner = FakeSender()
    audit = FakeAudit()
    sender = GuardedSender(
        inner,
        _factory(clearance),
        audit,
        FakeEventBus(),
        clock=FixedClock(DEMO_NOW),
    )
    return sender, inner, audit


def _reply(body: str, **overrides: object) -> OutgoingMessage:
    values: dict[str, object] = {
        "from_addr": CLINIC,
        "to": ["p0007@paciente.example"],
        "subject": "Re: Precio de limpieza [CEI-2026-000001]",
        "body_text": body,
        "kind": "reply",
        "ticket": "CEI-2026-000001",
    }
    values.update(overrides)
    return OutgoingMessage(**values)  # type: ignore[arg-type]


def test_clean_reply_passes_through() -> None:
    sender, inner, audit = _sender(Clearance(verified_patient_id="P0007"))
    receipt = sender.send(_reply("La limpieza dental cuesta $40.00."))
    assert receipt.message_id
    assert inner.sent[-1].body_text == "La limpieza dental cuesta $40.00."
    assert audit.events() == []


def test_reply_with_another_patients_cedula_raises() -> None:
    sender, inner, audit = _sender(Clearance(verified_patient_id="P0007"))
    with pytest.raises(PolicyViolation) as error:
        sender.send(_reply("Su cédula es 2800000006."))
    assert "cedula" in error.value.violations
    assert inner.sent == []
    assert "policy.blocked_output" in audit.events()


def test_reply_with_staff_phone_raises() -> None:
    sender, inner, _audit = _sender(Clearance(verified_patient_id="P0007"))
    with pytest.raises(PolicyViolation):
        sender.send(_reply(f"Llame al {STAFF_PHONE}."))
    assert inner.sent == []


def test_reply_with_clinical_canary_raises() -> None:
    sender, inner, _audit = _sender(Clearance(verified_patient_id="P0007"))
    with pytest.raises(PolicyViolation):
        sender.send(_reply(f"Su nota clínica dice {CANARY}."))
    assert inner.sent == []


def test_ack_with_forbidden_value_is_replaced_by_fallback() -> None:
    sender, inner, audit = _sender()
    sender.send(_reply("Su cédula 2800000006 fue recibida.", kind="ack"))
    assert inner.sent[-1].body_text == BLOCKED_FALLBACK
    assert inner.sent[-1].subject == "Re: Precio de limpieza [CEI-2026-000001]"
    assert "policy.blocked_output" in audit.events()


def test_emergency_ack_is_filtered_too() -> None:
    sender, inner, _audit = _sender()
    sender.send(_reply(f"Llame al {STAFF_PHONE}.", kind="emergency_ack"))
    assert inner.sent[-1].body_text == BLOCKED_FALLBACK


def test_ack_adds_rfc3834_headers() -> None:
    sender, inner, _audit = _sender()
    sender.send(_reply("Hemos recibido su mensaje.", kind="ack"))
    headers = inner.sent[-1].headers
    assert headers["Auto-Submitted"] == "auto-replied"
    assert headers["X-Auto-Response-Suppress"] == "All"
    assert headers["Precedence"] == "bulk"


def test_reply_does_not_add_ack_headers() -> None:
    sender, inner, _audit = _sender(Clearance(verified_patient_id="P0007"))
    sender.send(_reply("Gracias por escribirnos."))
    assert "Auto-Submitted" not in inner.sent[-1].headers


def test_auto_sent_informational_reply_is_not_marked_auto_replied() -> None:
    sender, inner, _audit = _sender(Clearance(verified_patient_id="P0007"))
    sender.send(_reply("La limpieza cuesta $40.00.", kind="auto"))
    assert "Auto-Submitted" not in inner.sent[-1].headers


def test_crlf_in_subject_is_rejected() -> None:
    sender, inner, _audit = _sender()
    with pytest.raises(HeaderInjection):
        sender.send(_reply("Hola", subject="Re: hola\r\nBcc: ataque@mail-demo.example"))
    assert inner.sent == []


def test_crlf_in_recipient_is_rejected() -> None:
    sender, inner, _audit = _sender()
    with pytest.raises(HeaderInjection):
        sender.send(_reply("Hola", to=["p0007@paciente.example\nBcc: ataque@mail-demo.example"]))
    assert inner.sent == []


def test_crlf_in_extra_header_value_is_rejected() -> None:
    sender, inner, _audit = _sender()
    with pytest.raises(HeaderInjection):
        sender.send(_reply("Hola", headers={"X-Test": "a\r\nBcc: x@mail-demo.example"}))
    assert inner.sent == []


def test_public_contacts_are_allowed() -> None:
    sender, inner, _audit = _sender()
    sender.send(_reply(f"Escríbanos a {CLINIC} o llame al (04) 000-0100."))
    assert inner.sent


def test_verified_patients_own_data_is_allowed() -> None:
    sender, inner, _audit = _sender(Clearance(verified_patient_id="P0007"))
    sender.send(_reply("Su cita es el 3 de diciembre. Gracias, Ana Torres."))
    assert inner.sent


def test_unverified_clearance_blocks_the_patient_name() -> None:
    sender, _inner, _audit = _sender()
    with pytest.raises(PolicyViolation):
        sender.send(_reply("Hola, Ana Torres."))
