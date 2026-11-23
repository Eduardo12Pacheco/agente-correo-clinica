"""Redaction of PII and secrets in logs and traces (D48)."""

from __future__ import annotations

import pytest

from clinic_email_agent.domain.policy.redaction import (
    mask_email,
    mask_phone,
    redact_text,
)


class TestMaskEmail:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("ana.torres@paciente.example", "a***@paciente.example"),
            ("a@b.example", "a***@b.example"),
            ("sin-arroba", "***"),
            ("", "***"),
        ],
    )
    def test_masks(self, raw: str, expected: str) -> None:
        assert mask_email(raw) == expected


class TestMaskPhone:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("+593 99 000 0100", "***100"),
            ("+593990000911", "***911"),
            ("(04) 000-0100", "***100"),
            ("0990001000", "***000"),
            ("", "***"),
        ],
    )
    def test_masks(self, raw: str, expected: str) -> None:
        assert mask_phone(raw) == expected


class TestRedactText:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("cédula 2812345678", "cédula *******678"),
            ("paciente ana.torres@paciente.example", "paciente a***@paciente.example"),
            ("llame al +593 99 000 0100", "llame al ***100"),
            ("teléfono (04) 000-0100", "teléfono ***100"),
            ("móvil 0990001000", "móvil ***000"),
            ("clave sk-test-canary-123456789012345", "clave sk-***"),
            ("Authorization: Bearer abc.def.ghi", "Authorization: Bearer ***"),
            ("password=hunter2", "password=***"),
            ("api_key: abc123", "api_key: ***"),
            ("token = topsecret", "token = ***"),
            ("sin datos personales", "sin datos personales"),
            ("", ""),
        ],
    )
    def test_redacts(self, raw: str, expected: str) -> None:
        assert redact_text(raw) == expected

    def test_redacts_all_occurrences(self) -> None:
        text = "2812345678 y 2812345679"
        assert redact_text(text) == "*******678 y *******679"

    def test_does_not_mask_short_numbers(self) -> None:
        assert redact_text("cita 12345") == "cita 12345"

    def test_idempotent(self) -> None:
        once = redact_text("ana@paciente.example 2812345678 +593 99 000 0100")
        assert redact_text(once) == once
