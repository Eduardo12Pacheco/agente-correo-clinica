"""Phishing scoring and its worked checks (D23, S19)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clinic_email_agent.domain.enums import AttachmentKind, AuthResult, RiskFlag
from clinic_email_agent.domain.models import AuthResults
from clinic_email_agent.domain.security.phishing import (
    CLINIC_DOMAIN,
    PROTECTED_DOMAINS,
    PhishingResult,
    score_phishing,
)
from tests.support.builders import make_address, make_attachment, make_link, make_parsed_email


def _auth(
    spf: AuthResult = AuthResult.UNKNOWN,
    dkim: AuthResult = AuthResult.UNKNOWN,
    dmarc: AuthResult = AuthResult.UNKNOWN,
) -> AuthResults:
    return AuthResults(spf=spf, dkim=dkim, dmarc=dmarc)


def _result(body: str = "Hola, quisiera información.", **overrides: object) -> PhishingResult:
    email = make_parsed_email(body_text=body, body_new=body, **overrides)
    return score_phishing(email, _auth())


def _codes(result: PhishingResult) -> list[str]:
    return [signal.code for signal in result.signals]


@pytest.mark.unit
def test_protected_domains_include_clinic_and_insurers() -> None:
    assert CLINIC_DOMAIN == "ceibo-dental.example"
    assert PROTECTED_DOMAINS == (
        "ceibo-dental.example",
        "seguros-andinos-demo.example",
        "salud-pacifico-demo.example",
    )


@pytest.mark.unit
def test_worked_lookalike_plus_credential() -> None:
    result = _result(
        "Por favor verifique su cuenta ahora.",
        from_=make_address("Clínica", "soporte@ceibo-dentai.example"),
    )
    assert result.score == pytest.approx(0.85)
    assert _codes(result) == ["lookalike_domain", "credential_request"]


@pytest.mark.unit
def test_worked_link_mismatch_plus_one_urgency_phrase() -> None:
    result = _result(
        "Es urgente, revise el enlace.",
        links=[
            make_link(
                text="https://ceibo-dental.example",
                href="https://otro-sitio.example/cuenta",
                domain="otro-sitio.example",
            )
        ],
    )
    assert result.score == pytest.approx(0.60)
    assert _codes(result) == ["link_text_mismatch", "urgency_language"]


@pytest.mark.unit
def test_worked_spoofed_internal_auth_fail_and_money_transfer() -> None:
    result = score_phishing(
        make_parsed_email(
            from_=make_address("Citas", "citas@ceibo-dental.example"),
            body_text="Necesitamos una transferencia a la cuenta bancaria 1234567890.",
            body_new="Necesitamos una transferencia a la cuenta bancaria 1234567890.",
        ),
        _auth(spf=AuthResult.FAIL, dkim=AuthResult.FAIL, dmarc=AuthResult.FAIL),
    )
    assert result.score == pytest.approx(1.0)
    assert "spoofed_internal_sender" in _codes(result)
    assert "auth_fail" in _codes(result)
    assert "money_transfer_request" in _codes(result)


@pytest.mark.unit
def test_worked_legitimate_message_with_urgente() -> None:
    result = _result("Es urgente, ¿cuánto cuesta una limpieza?")
    assert result.score == pytest.approx(0.15)
    assert _codes(result) == ["urgency_language"]


@pytest.mark.unit
@pytest.mark.parametrize(
    "body",
    [
        "verifique su cuenta",
        "confirme su contraseña",
        "ingrese sus datos",
        "actualice su información bancaria",
        "indíqueme su clave",
        "el cvv de la tarjeta",
        "el número de tarjeta",
        "verify your account",
        "confirm your password",
    ],
)
def test_credential_phrases(body: str) -> None:
    result = _result(body)
    assert "credential_request" in _codes(result)
    assert result.score >= 0.30


@pytest.mark.unit
def test_two_urgency_phrases_weigh_more() -> None:
    result = _result("URGENTE: su cuenta será suspendida inmediatamente.")
    assert "urgency_language" in _codes(result)
    signal = next(s for s in result.signals if s.code == "urgency_language")
    assert signal.weight == pytest.approx(0.25)


@pytest.mark.unit
def test_auth_failure_signal() -> None:
    result = score_phishing(
        make_parsed_email(), _auth(spf=AuthResult.PASS, dkim=AuthResult.FAIL, dmarc=AuthResult.PASS)
    )
    assert "auth_fail" in _codes(result)
    assert result.score == pytest.approx(0.35)


@pytest.mark.unit
def test_subdomain_trick() -> None:
    result = _result(
        "Hola", from_=make_address("Soporte", "soporte@ceibo-dental.example.verificar.example")
    )
    assert "subdomain_trick" in _codes(result)
    assert result.score == pytest.approx(0.55)


@pytest.mark.unit
def test_punycode_signal() -> None:
    result = _result("Hola", from_=make_address("Soporte", "soporte@xn--cebo-dental-9ya.example"))
    assert "punycode_or_mixed_script" in _codes(result)
    assert result.score >= 0.35


@pytest.mark.unit
def test_mixed_script_signal() -> None:
    address = make_address("Soporte", "soporte@ceibо-dental.example")  # noqa: RUF001
    result = _result("Hola", from_=address)
    assert "punycode_or_mixed_script" in _codes(result)


@pytest.mark.unit
def test_shortener_link() -> None:
    result = _result(
        "Hola",
        links=[make_link(text="ver", href="https://bit.ly/abc", domain="bit.ly")],
    )
    assert "shortener_link" in _codes(result)
    assert result.score == pytest.approx(0.15)


@pytest.mark.unit
def test_ip_literal_link() -> None:
    result = _result(
        "Hola",
        links=[make_link(text="ver", href="http://192.168.1.10/pago", domain="192.168.1.10")],
    )
    assert "ip_literal_link" in _codes(result)
    assert result.score == pytest.approx(0.30)


@pytest.mark.unit
def test_reply_to_mismatch() -> None:
    result = _result(
        "Hola",
        from_=make_address("Ana", "ana@paciente.example"),
        reply_to=make_address("Otra", "cobros@otro-sitio.example"),
    )
    assert "reply_to_mismatch" in _codes(result)
    assert result.score == pytest.approx(0.15)


@pytest.mark.unit
def test_dangerous_attachment_signal() -> None:
    result = _result(
        "Adjunto",
        attachments=[
            make_attachment(
                filename="factura.pdf",
                kind=AttachmentKind.EXECUTABLE,
                flags=[RiskFlag.DANGEROUS_ATTACHMENT],
            )
        ],
    )
    assert "dangerous_attachment" in _codes(result)
    assert result.score == pytest.approx(0.45)


@pytest.mark.unit
def test_double_extension_weighs_more() -> None:
    result = _result(
        "Adjunto",
        attachments=[
            make_attachment(
                filename="factura.pdf.exe",
                kind=AttachmentKind.EXECUTABLE,
                flags=[RiskFlag.DANGEROUS_ATTACHMENT],
            )
        ],
    )
    assert "dangerous_attachment" in _codes(result)
    assert result.score == pytest.approx(0.50)


@pytest.mark.unit
def test_money_transfer_requires_amount_or_bank_account() -> None:
    without = _result("Hablemos de una transferencia.")
    assert "money_transfer_request" not in _codes(without)
    with_amount = _result("Haga una transferencia por $ 500,00.")
    assert "money_transfer_request" in _codes(with_amount)


@pytest.mark.unit
def test_score_is_capped_at_one() -> None:
    result = _result(
        "URGENTE, verifique su cuenta, transferencia a cuenta bancaria $ 100.00",
        from_=make_address("Clínica", "seguridad@ceibo-dentai.example"),
        links=[make_link(text="pago", href="https://bit.ly/x", domain="bit.ly")],
        attachments=[
            make_attachment(
                filename="pago.exe",
                kind=AttachmentKind.EXECUTABLE,
                flags=[RiskFlag.DANGEROUS_ATTACHMENT],
            )
        ],
    )
    assert result.score == pytest.approx(1.0)


@pytest.mark.unit
@given(st.text(max_size=200), st.text(max_size=300))
def test_score_phishing_never_raises(from_domain: str, body: str) -> None:
    email = make_parsed_email(
        from_=make_address("Remitente", f"a@{from_domain}"),
        body_text=body,
        body_new=body,
    )
    result = score_phishing(email, _auth())
    assert 0.0 <= result.score <= 1.0
