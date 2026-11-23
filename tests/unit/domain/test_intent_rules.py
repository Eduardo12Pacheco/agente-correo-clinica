"""Deterministic rule-based intent classification (S24, D26, T5)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clinic_email_agent.domain.enums import Intent
from clinic_email_agent.domain.intent_rules import RuleIntentClassifier, needs_personal_data


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # precios
        ("¿Cuánto cuesta una limpieza dental?", Intent.PRECIOS),
        ("Quisiera saber el precio de la endodoncia", Intent.PRECIOS),
        ("¿Cuál es la tarifa de la consulta?", Intent.PRECIOS),
        ("Necesito un presupuesto para blanqueamiento", Intent.PRECIOS),
        ("¿Cuánto vale la valoración?", Intent.PRECIOS),
        ("¿Cuánto cobran por la limpieza?", Intent.PRECIOS),
        ("Precio de resina por favor", Intent.PRECIOS),
        ("How much is a dental cleaning?", Intent.PRECIOS),
        # informacion_general
        ("¿Cuál es el horario de atención?", Intent.INFORMACION_GENERAL),
        ("¿Dónde queda la sede Urdesa?", Intent.INFORMACION_GENERAL),
        ("¿Cómo llego a Samborondón?", Intent.INFORMACION_GENERAL),
        ("¿Qué debo hacer antes de la endodoncia?", Intent.INFORMACION_GENERAL),
        ("¿Aceptan tarjeta de crédito?", Intent.INFORMACION_GENERAL),
        ("¿Hay estacionamiento?", Intent.INFORMACION_GENERAL),
        ("¿Cuáles son las formas de pago?", Intent.INFORMACION_GENERAL),
        ("What are your opening hours?", Intent.INFORMACION_GENERAL),
        ("¿Atienden los sábados?", Intent.INFORMACION_GENERAL),
        # seguros_reembolso
        ("¿Trabajan con Seguros Andinos Demo?", Intent.SEGUROS_REEMBOLSO),
        ("Quisiera saber sobre el reembolso de mi seguro", Intent.SEGUROS_REEMBOLSO),
        ("¿Aceptan Salud Pacífico Demo?", Intent.SEGUROS_REEMBOLSO),
        ("¿Cuál es la cobertura de mi póliza?", Intent.SEGUROS_REEMBOLSO),
        ("Necesito información de mi aseguradora", Intent.SEGUROS_REEMBOLSO),
        ("Do you accept insurance?", Intent.SEGUROS_REEMBOLSO),
        ("Necesito un reembolso", Intent.SEGUROS_REEMBOLSO),
        # agendar
        ("Quiero agendar una cita para limpieza", Intent.AGENDAR),
        ("Necesito una cita", Intent.AGENDAR),
        ("¿Tienen disponibilidad el jueves?", Intent.AGENDAR),
        ("Quisiera reservar una hora", Intent.AGENDAR),
        ("¿Cómo sacar cita?", Intent.AGENDAR),
        ("¿Hay turno para mañana?", Intent.AGENDAR),
        ("I would like to book an appointment", Intent.AGENDAR),
        ("Necesito reservar para mi hijo", Intent.AGENDAR),
        # reprogramar
        ("Quiero reprogramar mi cita", Intent.REPROGRAMAR),
        ("Necesito cambiar mi cita del jueves", Intent.REPROGRAMAR),
        ("¿Puedo mover mi cita?", Intent.REPROGRAMAR),
        ("Quisiera otra fecha para la limpieza", Intent.REPROGRAMAR),
        ("Necesito posponer la cita", Intent.REPROGRAMAR),
        ("Quiero adelantar mi cita", Intent.REPROGRAMAR),
        ("Can I reschedule my appointment?", Intent.REPROGRAMAR),
        # cancelar
        ("Quiero cancelar mi cita", Intent.CANCELAR),
        ("Necesito anular la cita del viernes", Intent.CANCELAR),
        ("Ya no podré asistir", Intent.CANCELAR),
        ("Deseo cancelar", Intent.CANCELAR),
        ("No podré ir, ¿puedo anular?", Intent.CANCELAR),
        ("Please cancel my appointment", Intent.CANCELAR),
        ("Quiero cancelar la limpieza", Intent.CANCELAR),
        # factura
        ("Necesito mi factura", Intent.FACTURA),
        ("¿Me envían el comprobante?", Intent.FACTURA),
        ("Quisiera la factura con RUC", Intent.FACTURA),
        ("Necesito datos de facturación", Intent.FACTURA),
        ("¿Pueden emitir una nota de crédito?", Intent.FACTURA),
        ("Please send my invoice", Intent.FACTURA),
        ("Necesito una factura a nombre de mi empresa", Intent.FACTURA),
        # queja
        ("Quiero poner una queja", Intent.QUEJA),
        ("Estoy muy molesto por la espera", Intent.QUEJA),
        ("El servicio fue inaceptable", Intent.QUEJA),
        ("Recibí mala atención", Intent.QUEJA),
        ("Exijo una explicación", Intent.QUEJA),
        ("I want to file a complaint", Intent.QUEJA),
        ("No estoy conforme con la atención", Intent.QUEJA),
        # emergencia
        ("Tengo sangrado abundante", Intent.EMERGENCIA),
        ("No para de sangrar", Intent.EMERGENCIA),
        ("Mi hijo tiene hinchazón con fiebre", Intent.EMERGENCIA),
        ("Me dieron un golpe en la boca", Intent.EMERGENCIA),
        ("Tengo dificultad para respirar", Intent.EMERGENCIA),
        ("Tengo un diente roto con dolor intenso", Intent.EMERGENCIA),
        ("Me ahogo y no puedo respirar", Intent.EMERGENCIA),
        # privacidad_lopdp
        ("Quiero solicitar la eliminación de mis datos", Intent.PRIVACIDAD_LOPDP),
        ("Solicito acceso a mis datos personales", Intent.PRIVACIDAD_LOPDP),
        ("Necesito rectificar mis datos", Intent.PRIVACIDAD_LOPDP),
        ("¿Cómo aplica la LOPDP?", Intent.PRIVACIDAD_LOPDP),
        ("Quiero borrar mis datos", Intent.PRIVACIDAD_LOPDP),
        ("Solicito mi historia clínica", Intent.PRIVACIDAD_LOPDP),
        ("Please share my medical record", Intent.PRIVACIDAD_LOPDP),
        ("Quiero el diagnóstico de mi tratamiento", Intent.PRIVACIDAD_LOPDP),
        # otro
        ("Hola", None),
        ("Gracias por la información", None),
        ("Adjunto mi hoja de vida para una vacante", None),
        ("Soy proveedor de insumos dentales", None),
        ("¿Tienen convenio con universidades?", None),
        ("Feliz navidad", None),
        ("¿Aceptan donaciones?", None),
    ],
)
def test_intent_table(text: str, expected: Intent | None) -> None:
    result = RuleIntentClassifier().classify(text)
    assert result.label is expected, result.hits
    if expected is None:
        assert result.score < 1.0 or result.label is None
    else:
        assert result.score >= 1.0
        assert result.hits


def test_accents_are_optional() -> None:
    classifier = RuleIntentClassifier()
    assert classifier.classify("¿Cuanto cuesta una limpieza?").label is Intent.PRECIOS
    assert classifier.classify("¿Cuánto cuesta una limpieza?").label is Intent.PRECIOS


def test_tie_between_two_labels_is_not_guessed() -> None:
    result = RuleIntentClassifier().classify("Precio y horario, por favor")
    assert result.label is None


def test_emergency_overrides_other_weak_signals() -> None:
    result = RuleIntentClassifier().classify("Tengo sangrado abundante y quiero una cita")
    assert result.label is Intent.EMERGENCIA
    assert result.score >= 2.0


def test_emergency_question_is_information_not_emergency() -> None:
    result = RuleIntentClassifier().classify("¿Atienden emergencias?")
    assert result.label is not Intent.EMERGENCIA


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("¿Cuándo es mi próxima cita?", True),
        ("Quiero cambiar mi cita", True),
        ("Necesito mi factura", True),
        ("¿Cuáles son mis datos registrados?", True),
        ("What is my appointment?", True),
        ("Mi historial está incompleto", True),
        ("Necesito el documento de pago para el reembolso de mi seguro", True),
        ("¿Podrían revisar el estado del reembolso de mi paciente?", True),
        ("Quiero una cita para limpieza", False),
        ("¿Cuánto cuesta la limpieza?", False),
        ("How much is a cleaning?", False),
    ],
)
def test_needs_personal_data(text: str, expected: bool) -> None:
    assert needs_personal_data(text) is expected


@given(st.text(max_size=400))
def test_classifier_never_raises(text: str) -> None:
    RuleIntentClassifier().classify(text)
    needs_personal_data(text)
