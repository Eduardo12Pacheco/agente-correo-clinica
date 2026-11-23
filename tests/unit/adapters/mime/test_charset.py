"""Charset decoding: declared charset then the D16 fallback chain (S10)."""

from __future__ import annotations

import pytest

from clinic_email_agent.adapters.mime.charset import decode_bytes, decode_header_value


@pytest.mark.unit
def test_declared_iso_8859_1() -> None:
    text, warnings = decode_bytes("Información de ñandú".encode("iso-8859-1"), "iso-8859-1")
    assert text == "Información de ñandú"
    assert warnings == []


@pytest.mark.unit
def test_declared_windows_1252_smart_quotes() -> None:
    raw = "“Precio” — señor".encode("windows-1252")
    text, warnings = decode_bytes(raw, "windows-1252")
    assert "“Precio”" in text
    assert "señor" in text
    assert warnings == []


@pytest.mark.unit
def test_utf8_declared() -> None:
    text, warnings = decode_bytes("Limpieza áéíóú".encode(), "utf-8")
    assert text == "Limpieza áéíóú"
    assert warnings == []


@pytest.mark.unit
def test_utf16_declared_wrongly_falls_back_to_utf8() -> None:
    text, warnings = decode_bytes("Hola, señor".encode(), "utf-16")
    assert text == "Hola, señor"
    assert warnings


@pytest.mark.unit
def test_unknown_charset_name_falls_back() -> None:
    text, warnings = decode_bytes("Horario del sábado".encode(), "x-no-existe")
    assert text == "Horario del sábado"
    assert "charset_desconocido:x-no-existe" in warnings


@pytest.mark.unit
def test_missing_declared_charset_uses_utf8() -> None:
    text, warnings = decode_bytes(b"Cita confirmada", None)
    assert text == "Cita confirmada"
    assert warnings == []


@pytest.mark.unit
def test_undefined_bytes_fall_back_to_windows_1252() -> None:
    raw = b"Caf\xe9 con leche"
    text, warnings = decode_bytes(raw, None)
    assert text == "Café con leche"
    assert "fallback:windows-1252" in warnings


@pytest.mark.unit
def test_never_raises_on_arbitrary_bytes() -> None:
    text, _ = decode_bytes(b"\xff\xfe\x00\x81\x00", "utf-8")
    assert isinstance(text, str)


@pytest.mark.unit
def test_rfc2047_encoded_subject() -> None:
    assert decode_header_value("=?ISO-8859-1?Q?Informaci=F3n?=") == "Información"


@pytest.mark.unit
def test_rfc2047_mixed_plain_and_encoded() -> None:
    value = "=?UTF-8?B?SG9yYXJpbw==?= del sábado"
    assert decode_header_value(value) == "Horario del sábado"


@pytest.mark.unit
def test_plain_header_is_returned_unchanged() -> None:
    assert decode_header_value("Horario del sábado") == "Horario del sábado"
