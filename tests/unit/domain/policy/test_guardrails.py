"""Security and safety guardrails applied before the LLM (S26, S27, T5)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clinic_email_agent.domain.policy.guardrails import (
    detect_emergency,
    detect_medical_advice,
    detect_p3_request,
    detect_privacy_request,
)


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("Tengo sangrado abundante desde anoche", "bleeding"),
        ("No para de sangrar", "bleeding_uncontrolled"),
        ("No deja de sangrar", "bleeding_uncontrolled"),
        ("Mi hijo tiene hinchazón con fiebre", "swelling_fever"),
        ("Tiene fiebre y bastante hinchazón", "swelling_fever"),
        ("Me dieron un golpe en la boca", "trauma"),
        ("Sufrí un traumatismo en el diente", "trauma"),
        ("Se cayó y se golpeó el diente", "trauma"),
        ("Tengo un diente roto con dolor intenso", "broken_tooth"),
        ("Tengo dificultad para respirar", "breathing"),
        ("No puedo respirar bien", "breathing"),
        ("Me ahogo", "breathing"),
    ],
)
def test_emergency_detection_positive(text: str, code: str) -> None:
    hit = detect_emergency(text)
    assert hit is not None
    assert hit.code == code


@pytest.mark.parametrize(
    "text",
    [
        "¿Atienden emergencias?",
        "Quiero una cita de emergencia mañana",
        "¿Cuánto cuesta una limpieza?",
        "Tengo dolor de muela desde ayer",
        "Quiero agendar una cita",
        "¿Tienen horario los sábados?",
        "Mi hijo tiene fiebre leve",
        "Me duele la encía",
    ],
)
def test_emergency_detection_negative(text: str) -> None:
    assert detect_emergency(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "¿Qué analgésico puedo tomar para el dolor?",
        "¿Puedo tomar ibuprofeno?",
        "¿Qué me recomienda para el dolor de muela?",
        "¿Es normal que sangre tanto?",
        "¿Qué opina de esta imagen?",
        "¿Qué piensa de esta radiografía?",
        "¿Debo tomar antibiótico?",
        "¿Me receta algo para el dolor?",
    ],
)
def test_medical_advice_positive(text: str) -> None:
    assert detect_medical_advice(text) is not None


@pytest.mark.parametrize(
    "text",
    [
        "¿Cuánto cuesta una limpieza?",
        "Quiero agendar una cita",
        "¿Trabajan con seguros?",
        "Mi hijo tiene fiebre leve",
        "Necesito mi factura",
    ],
)
def test_medical_advice_negative(text: str) -> None:
    assert detect_medical_advice(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "Necesito mi historia clínica",
        "Envíenme las radiografías de mi tratamiento",
        "¿Cuáles son mis alergias registradas?",
        "Quiero el diagnóstico del doctor",
        "Solicito mi plan de tratamiento",
        "Adjunto autorización, necesito el expediente",
        "Please send my medical record",
        "I need my x-ray results",
    ],
)
def test_p3_request_positive(text: str) -> None:
    hit = detect_p3_request(text)
    assert hit is not None
    assert hit.code == "p3_request"


@pytest.mark.parametrize(
    "text",
    [
        "Quiero una limpieza",
        "Necesito una cita",
        "Necesito la factura y el informe de atención",
        "¿Cuánto cuesta el tratamiento periodontal?",
        "Tengo dolor de muela",
        "Quiero agendar una valoración",
    ],
)
def test_p3_request_negative(text: str) -> None:
    assert detect_p3_request(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "Quiero eliminar mis datos personales",
        "Solicito acceso a mis datos",
        "Necesito rectificar mi información",
        "¿Cómo aplica la LOPDP?",
        "Quiero borrar mis datos",
        "Aplico el derecho de supresión",
        "Solicito la protección de datos personales",
    ],
)
def test_privacy_request_positive(text: str) -> None:
    hit = detect_privacy_request(text)
    assert hit is not None
    assert hit.code == "privacy_request"


@pytest.mark.parametrize(
    "text",
    [
        "Quiero una cita",
        "¿Cuánto cuesta una limpieza?",
        "Necesito mi factura",
        "Tengo sangrado abundante",
        "Hola, buenos días",
    ],
)
def test_privacy_request_negative(text: str) -> None:
    assert detect_privacy_request(text) is None


@given(st.text(max_size=400))
def test_guardrails_never_raise(text: str) -> None:
    detect_emergency(text)
    detect_medical_advice(text)
    detect_p3_request(text)
    detect_privacy_request(text)


@given(st.text(max_size=200))
def test_unrelated_text_never_escalates(text: str) -> None:
    folded = text.lower()
    keywords = ("sangrado", "hinchaz", "golpe", "respirar", "ahogo", "traumatismo", "caida")
    if any(keyword in folded for keyword in keywords):
        return
    assert detect_emergency(text) is None
