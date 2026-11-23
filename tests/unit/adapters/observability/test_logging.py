"""Tests for PII-redacting structured logging (D48/T10)."""

from __future__ import annotations

import json
import logging

import pytest
import structlog

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.observability.logging import configure_logging, redact_processor
from clinic_email_agent.adapters.observability.redact import redact_mapping, redact_text

CANARY_KEY = "sk-test-canary-123456789012345"
RAW_BODY = (
    "Paciente Ana Demo, cédula 2812345678, teléfono +593 99 000 1001, "
    "correo ana.demo@paciente.example. Llame al 0990001001. "
    f"Clave {CANARY_KEY} y Bearer abc.def.ghi"
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("cedula 1710034065", "cedula *******065"),
        ("cedula 2812345678", "cedula *******678"),
        ("telefono 09 9000 1001", "telefono ***001"),
        ("correo ana.demo@paciente.example", "correo a***@paciente.example"),
        ("correo x@y.example", "correo x***@y.example"),
        ("telefono +593 99 000 1001", "telefono ***001"),
        ("telefono (04) 000-0100", "telefono ***100"),
        ("telefono 0990001001", "telefono ***001"),
        ("clave password=hunter2", "clave password=***"),
        ("token: abc123", "token: ***"),
        ("secret=top", "secret=***"),
        ("authorization: Basic-abc", "authorization: ***"),
        ("api_key=xyz", "api_key=***"),
        (CANARY_KEY, "sk-***"),
        ("Bearer abc.def", "Bearer ***"),
        ("no hay datos", "no hay datos"),
        ("", ""),
        ("correo a@b.example y b@c.example", "correo a***@b.example y b***@c.example"),
        ("+593990001001", "***001"),
        ("cedula 123", "cedula 123"),
        ("email sin arroba", "email sin arroba"),
        ("password sin valor", "password sin valor"),
        ("sk-corta", "sk-corta"),
        ("Bearer", "Bearer"),
        ("API_KEY=abc", "API_KEY=***"),
    ],
)
def test_redaction_table(raw: str, expected: str) -> None:
    assert redact_text(raw) == expected


def test_redact_mapping_is_recursive_and_does_not_mutate() -> None:
    payload = {
        "patient": {"email": "ana.demo@paciente.example", "phone": "+593 99 000 1001"},
        "items": ["2812345678", {"token": CANARY_KEY}],
        "count": 3,
        "none": None,
    }
    redacted = redact_mapping(payload)
    assert redacted == {
        "patient": {"email": "a***@paciente.example", "phone": "***001"},
        "items": ["*******678", {"token": "sk-***"}],
        "count": 3,
        "none": None,
    }
    assert payload["patient"]["email"] == "ana.demo@paciente.example"


def test_redact_processor_applies_to_every_string() -> None:
    event = redact_processor(None, "info", {"event": RAW_BODY, "extra": "2812345678"})
    assert "2812345678" not in event["event"]
    assert "ana.demo@paciente.example" not in event["event"]
    assert CANARY_KEY not in event["event"]
    assert event["extra"] == "*******678"


def test_json_logging_redacts_pii_and_secrets(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(AgentSettings(log_level="DEBUG"), mode="json")
    logger = structlog.get_logger("clinic.test")
    logger.info("mail.received", body=RAW_BODY, attempt=1)
    output = capsys.readouterr().out.strip().splitlines()[-1]
    payload = json.loads(output)
    assert payload["event"] == "mail.received"
    assert "2812345678" not in output
    assert "ana.demo@paciente.example" not in output
    assert CANARY_KEY not in output
    assert payload["attempt"] == 1
    assert payload["level"] == "info"


def test_console_logging_redacts_without_json(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(AgentSettings(log_level="INFO"), mode="console")
    structlog.get_logger("clinic.test").warning("policy.blocked_output", body=RAW_BODY)
    output = capsys.readouterr().out
    assert "policy.blocked_output" in output
    assert "2812345678" not in output
    assert CANARY_KEY not in output


def test_uvicorn_and_stdlib_loggers_propagate_to_structlog(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging(AgentSettings(log_level="INFO"), mode="json")
    logging.getLogger("uvicorn.error").info("Started server with %s", "body " + RAW_BODY)
    output = capsys.readouterr().out
    assert "2812345678" not in output
    assert "Started server" in output
    uvicorn = logging.getLogger("uvicorn.error")
    assert uvicorn.propagate is True
    assert uvicorn.handlers == []


def test_configure_logging_is_idempotent(capsys: pytest.CaptureFixture[str]) -> None:
    settings = AgentSettings(log_level="INFO")
    configure_logging(settings, mode="json")
    configure_logging(settings, mode="console")
    structlog.get_logger("clinic.test").info("once")
    output = capsys.readouterr().out
    assert len([line for line in output.splitlines() if "once" in line]) == 1
