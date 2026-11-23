"""Header-based classification (D22, S17)."""

from __future__ import annotations

import pytest

from clinic_email_agent.domain.enums import AuthResult, MailCategory
from clinic_email_agent.domain.models import AuthResults
from clinic_email_agent.domain.security.headers import (
    HeaderVerdict,
    classify_headers,
    is_role_address,
    parse_authentication_results,
)
from tests.support.builders import make_address, make_parsed_email


def _verdict(**overrides: object) -> HeaderVerdict:
    return classify_headers(make_parsed_email(**overrides))


@pytest.mark.unit
@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"headers": {"auto-submitted": "auto-replied"}}, MailCategory.AUTO_REPLY),
        ({"headers": {"auto-submitted": "auto-generated"}}, MailCategory.AUTO_REPLY),
        ({"headers": {"auto-submitted": "no"}}, MailCategory.REQUEST),
        ({"headers": {"x-autoreply": "yes"}}, MailCategory.AUTO_REPLY),
        ({"headers": {"x-autorespond": "yes"}}, MailCategory.AUTO_REPLY),
        ({"headers": {"precedence": "auto_reply"}}, MailCategory.AUTO_REPLY),
        ({"subject": "Auto: estoy de vacaciones"}, MailCategory.AUTO_REPLY),
        ({"subject": "Automatic reply: fuera de la oficina"}, MailCategory.AUTO_REPLY),
        ({"subject": "Respuesta automática: no disponible"}, MailCategory.AUTO_REPLY),
        ({"subject": "Fuera de la oficina hasta el lunes"}, MailCategory.AUTO_REPLY),
        ({"subject": "Out of office: back on Monday"}, MailCategory.AUTO_REPLY),
        ({"subject": "Autoreply: received"}, MailCategory.AUTO_REPLY),
        (
            {"headers": {"content-type": "multipart/report"}, "report_type": "delivery-status"},
            MailCategory.BOUNCE,
        ),
        (
            {
                "headers": {"content-type": "multipart/report"},
                "report_type": "disposition-notification",
            },
            MailCategory.BOUNCE,
        ),
        ({"headers": {"return-path": "<>"}}, MailCategory.BOUNCE),
        (
            {"from_": make_address("Mailer Daemon", "mailer-daemon@paciente.example")},
            MailCategory.BOUNCE,
        ),
        (
            {"from_": make_address("Postmaster", "postmaster@paciente.example")},
            MailCategory.BOUNCE,
        ),
        ({"headers": {"x-failed-recipients": "ana@paciente.example"}}, MailCategory.BOUNCE),
        ({"headers": {"list-id": "<lista.ejemplo>"}}, MailCategory.NEWSLETTER),
        ({"headers": {"list-unsubscribe": "<mailto:baja@ejemplo>"}}, MailCategory.NEWSLETTER),
        ({"headers": {"precedence": "bulk"}}, MailCategory.NEWSLETTER),
        ({"headers": {"precedence": "list"}}, MailCategory.NEWSLETTER),
        ({"headers": {"precedence": "junk"}}, MailCategory.NEWSLETTER),
        (
            {"from_": make_address("Boletín", "newsletter@correo-ejemplo.example")},
            MailCategory.NEWSLETTER,
        ),
        (
            {"from_": make_address("Sin respuesta", "no-reply@correo-ejemplo.example")},
            MailCategory.NEWSLETTER,
        ),
        (
            {"from_": make_address("Notificaciones", "notificaciones@correo-ejemplo.example")},
            MailCategory.NEWSLETTER,
        ),
        (
            {
                "headers": {
                    "list-id": "<lista.ejemplo>",
                    "auto-submitted": "auto-replied",
                    "return-path": "<>",
                }
            },
            MailCategory.BOUNCE,
        ),
        (
            {"headers": {"list-id": "<lista.ejemplo>", "auto-submitted": "auto-replied"}},
            MailCategory.AUTO_REPLY,
        ),
        ({"headers": {}}, MailCategory.REQUEST),
    ],
)
def test_classify_headers(overrides: dict[str, object], expected: MailCategory) -> None:
    assert _verdict(**overrides).category is expected


@pytest.mark.unit
def test_classify_headers_reports_reasons() -> None:
    verdict = _verdict(headers={"auto-submitted": "auto-replied"})
    assert verdict.reasons == ("auto_submitted",)

    bounce = _verdict(headers={"return-path": "<>", "x-failed-recipients": "a@b.example"})
    assert bounce.category is MailCategory.BOUNCE
    assert bounce.reasons == ("null_return_path", "failed_recipients")


@pytest.mark.unit
def test_classify_headers_request_has_no_reasons() -> None:
    verdict = _verdict()
    assert verdict.category is MailCategory.REQUEST
    assert verdict.reasons == ()


@pytest.mark.unit
@pytest.mark.parametrize(
    "addr",
    [
        "mailer-daemon@example.com",
        "postmaster@example.com",
        "newsletter@example.com",
        "news@example.com",
        "marketing@example.com",
        "noreply@example.com",
        "no-reply@example.com",
        "donotreply@example.com",
        "do-not-reply@example.com",
        "notificaciones@example.com",
        "NO-REPLY@EXAMPLE.COM",
    ],
)
def test_role_addresses(addr: str) -> None:
    assert is_role_address(addr) is True


@pytest.mark.unit
@pytest.mark.parametrize(
    "addr",
    [
        "ana.torres@paciente.example",
        "citas@ceibo-dental.example",
        "recepcion@correo-ejemplo.example",
    ],
)
def test_non_role_addresses(addr: str) -> None:
    assert is_role_address(addr) is False


@pytest.mark.unit
def test_none_address_is_a_role_address() -> None:
    assert is_role_address(None) is True


@pytest.mark.unit
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("mx.example; spf=pass smtp.mailfrom=a@b; dkim=pass; dmarc=pass", (AuthResult.PASS,) * 3),
        ("mx.example; spf=fail smtp.mailfrom=a@b; dkim=fail; dmarc=fail", (AuthResult.FAIL,) * 3),
        (
            "mx.example; spf=none; dkim=unknown; dmarc=none",
            (AuthResult.NONE, AuthResult.UNKNOWN, AuthResult.NONE),
        ),
        ("spf=softfail", (AuthResult.UNKNOWN,)),
        ("", (AuthResult.UNKNOWN,) * 3),
        ("SPF=PASS DKIM=FAIL DMARC=PASS", (AuthResult.PASS, AuthResult.FAIL, AuthResult.PASS)),
        (
            "dkim=pass header.i=@a; dkim=fail header.i=@b",
            (AuthResult.UNKNOWN, AuthResult.FAIL, AuthResult.UNKNOWN),
        ),
        ("spf=none dkim=none dmarc=none", (AuthResult.NONE,) * 3),
    ],
)
def test_parse_authentication_results(value: str, expected: tuple[AuthResult, ...]) -> None:
    result = parse_authentication_results(value)
    assert result == AuthResults(
        spf=expected[0],
        dkim=expected[1] if len(expected) > 1 else AuthResult.UNKNOWN,
        dmarc=expected[2] if len(expected) > 2 else AuthResult.UNKNOWN,
    )


@pytest.mark.unit
def test_parse_authentication_results_none_value() -> None:
    assert parse_authentication_results(None) == AuthResults()
