"""Quoted-reply and signature stripping (D18, S12)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clinic_email_agent.adapters.mime.quotes import split_reply

GMAIL_ES = """Buenas tardes, ¿me confirman el precio?

El lun, 30 nov 2026 a las 16:05, Recepción (<citas@ceibo-dental.example>) escribió:
> La limpieza cuesta $40.00.
> Dura 45 minutos.
"""

GMAIL_EN = """Thanks, that works for me.

On Mon, Nov 30, 2026 at 4:05 PM Recepción <citas@ceibo-dental.example> wrote:
> Your appointment is confirmed.
"""

OUTLOOK_ES = """Confirmo la cita, gracias.

De: Recepción <citas@ceibo-dental.example>
Enviado el: lunes, 30 de noviembre de 2026 16:05
Para: Ana Torres <ana.torres@paciente.example>
Asunto: Consulta de valoración

Su cita quedó registrada.
"""

OUTLOOK_EN = """Confirmo, gracias.

From: Recepción <citas@ceibo-dental.example>
Sent: Monday, November 30, 2026 4:05 PM
To: Ana Torres <ana.torres@paciente.example>
Subject: Consulta de valoración

Your appointment is confirmed.
"""

ORIGINAL_ES = """Mi respuesta va arriba.

-----Mensaje original-----
De: Recepción
Enviado: lunes
Asunto: Cita

Texto anterior.
"""

FORWARDED_ES = """Les reenvío el mensaje de la clínica, ¿sigue vigente?

---------- Mensaje reenviado ----------
De: Recepción <citas@ceibo-dental.example>
Asunto: Lista de precios

Limpieza $40.00.
"""

BOTTOM_POSTED = """> La limpieza cuesta $40.00.
> Dura 45 minutos.
Gracias, entonces agendo para el jueves.
"""

BOTTOM_POSTED_GMAIL = """> Precio anterior
> Segunda línea
Sí, me sirve el jueves.
"""

SIGNATURE = """Solicito una cita para limpieza.
Gracias.

-- 
Ana Torres
+593 99 000 1001
"""

MOBILE_SIGNATURE = """Confirmo la cita.

Enviado desde mi iPhone
"""


@pytest.mark.unit
def test_gmail_spanish_quote() -> None:
    result = split_reply(GMAIL_ES)
    assert result.body_new == "Buenas tardes, ¿me confirman el precio?"
    assert "La limpieza cuesta $40.00." in result.quoted
    assert result.forwarded == ""
    assert result.signature == ""


@pytest.mark.unit
def test_gmail_english_quote() -> None:
    result = split_reply(GMAIL_EN)
    assert result.body_new == "Thanks, that works for me."
    assert "Your appointment is confirmed." in result.quoted


@pytest.mark.unit
def test_outlook_spanish_header_block() -> None:
    result = split_reply(OUTLOOK_ES)
    assert result.body_new == "Confirmo la cita, gracias."
    assert "Su cita quedó registrada." in result.quoted
    assert "Enviado el:" in result.quoted


@pytest.mark.unit
def test_outlook_english_header_block() -> None:
    result = split_reply(OUTLOOK_EN)
    assert result.body_new == "Confirmo, gracias."
    assert "Your appointment is confirmed." in result.quoted


@pytest.mark.unit
def test_original_message_separator_spanish() -> None:
    result = split_reply(ORIGINAL_ES)
    assert result.body_new == "Mi respuesta va arriba."
    assert "Texto anterior." in result.quoted


@pytest.mark.unit
def test_original_message_separator_english() -> None:
    text = "My reply.\n\n-----Original Message-----\nFrom: someone\nOld text."
    result = split_reply(text)
    assert result.body_new == "My reply."
    assert "Old text." in result.quoted


@pytest.mark.unit
def test_forwarded_block_goes_to_forwarded() -> None:
    result = split_reply(FORWARDED_ES)
    assert result.body_new == "Les reenvío el mensaje de la clínica, ¿sigue vigente?"
    assert "Limpieza $40.00." in result.forwarded
    assert result.quoted == ""


@pytest.mark.unit
def test_forwarded_block_english() -> None:
    text = "FYI.\n\n---------- Forwarded message ---------\nFrom: clinic\nOld prices."
    result = split_reply(text)
    assert result.body_new == "FYI."
    assert "Old prices." in result.forwarded


@pytest.mark.unit
def test_bottom_posted_reply_is_kept() -> None:
    result = split_reply(BOTTOM_POSTED)
    assert "Gracias, entonces agendo para el jueves." in result.body_new
    assert "La limpieza cuesta $40.00." in result.quoted


@pytest.mark.unit
def test_bottom_posted_gmail_quote() -> None:
    result = split_reply(BOTTOM_POSTED_GMAIL)
    assert result.body_new == "Sí, me sirve el jueves."


@pytest.mark.unit
def test_signature_delimiter() -> None:
    result = split_reply(SIGNATURE)
    assert result.body_new == "Solicito una cita para limpieza.\nGracias."
    assert "Ana Torres" in result.signature
    assert "+593 99 000 1001" in result.signature


@pytest.mark.unit
def test_mobile_signature() -> None:
    result = split_reply(MOBILE_SIGNATURE)
    assert result.body_new == "Confirmo la cita."
    assert "Enviado desde mi iPhone" in result.signature


@pytest.mark.unit
def test_single_quoted_line_is_not_a_run() -> None:
    result = split_reply("Hola.\n> una sola cita\nGracias.")
    assert "> una sola cita" in result.body_new


@pytest.mark.unit
def test_no_quote_returns_full_body() -> None:
    result = split_reply("Solo un mensaje normal.\nCon dos líneas.")
    assert result.body_new == "Solo un mensaje normal.\nCon dos líneas."
    assert result.quoted == ""
    assert result.forwarded == ""
    assert result.signature == ""


@pytest.mark.unit
def test_empty_text() -> None:
    result = split_reply("")
    assert result.body_new == ""
    assert result.quoted == ""


@pytest.mark.unit
@given(st.text(max_size=600))
def test_body_new_is_a_line_subsequence_of_the_original(text: str) -> None:
    result = split_reply(text)
    original = text.splitlines()
    position = 0
    for line in result.body_new.splitlines():
        while position < len(original) and original[position] != line:
            position += 1
        assert position < len(original)
        position += 1


@pytest.mark.unit
@given(st.text(max_size=600))
def test_split_reply_never_raises(text: str) -> None:
    result = split_reply(text)
    assert len(result.body_new) <= len(text)


WRAPPED_ON_WROTE = """Mi respuesta.

On Mon, Nov 30, 2026 at 4:05 PM Recepción
<citas@ceibo-dental.example> wrote:
> Texto citado anterior.
> Más texto citado.
"""

UNDERSCORE_SEPARATOR = """Respuesta nueva.

________________________________
De: Recepción
Asunto: Cita

Texto viejo.
"""

DASH_DELIMITER = """Cuerpo del mensaje.
--
Firma breve
"""

LONG_DASH_DELIMITER = """Cuerpo del mensaje.
--
linea 1
linea 2
linea 3
linea 4
linea 5
linea 6
linea 7
linea 8
linea 9
linea 10
linea 11
linea 12
linea 13
"""


@pytest.mark.unit
def test_wrapped_on_wrote_header_is_detected() -> None:
    result = split_reply(WRAPPED_ON_WROTE)
    assert result.body_new == "Mi respuesta."
    assert "Texto citado anterior." in result.quoted


@pytest.mark.unit
def test_underscore_separator_is_a_quote_cut() -> None:
    result = split_reply(UNDERSCORE_SEPARATOR)
    assert result.body_new == "Respuesta nueva."
    assert "Texto viejo." in result.quoted


@pytest.mark.unit
def test_double_dash_signature_delimiter() -> None:
    result = split_reply(DASH_DELIMITER)
    assert result.body_new == "Cuerpo del mensaje."
    assert "Firma breve" in result.signature


@pytest.mark.unit
def test_double_dash_with_many_following_lines_is_not_a_signature() -> None:
    result = split_reply(LONG_DASH_DELIMITER)
    assert "linea 13" in result.body_new
    assert result.signature == ""


@pytest.mark.unit
def test_bottom_posted_answer_below_marker() -> None:
    text = """El lun, 30 nov 2026, Recepción escribió:
> Precio anterior $35.00.
> Vigencia 2025.

Sí, confirmo el precio nuevo.
"""
    result = split_reply(text)
    assert result.body_new == "Sí, confirmo el precio nuevo."
    assert result.quoted == "> Precio anterior $35.00.\n> Vigencia 2025."


@pytest.mark.unit
def test_signature_without_body_before_it() -> None:
    result = split_reply("-- \nAna Torres")
    assert result.body_new == ""
    assert "Ana Torres" in result.signature
