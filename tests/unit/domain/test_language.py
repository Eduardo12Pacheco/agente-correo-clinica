"""Language detection table and Unicode property (S23, T2)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clinic_email_agent.domain.enums import Language
from clinic_email_agent.domain.language import detect_language


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Hola", Language.ES),
        ("Hola, ¿cómo está?", Language.ES),
        ("Buenos días, quisiera saber el precio de la limpieza.", Language.ES),
        ("Gracias por su ayuda", Language.ES),
        ("Necesito una cita para limpieza", Language.ES),
        ("Quiero cancelar mi cita del jueves", Language.ES),
        ("Hola, necesito ayuda con mi factura", Language.ES),
        ("¿Cuánto cuesta la limpieza dental?", Language.ES),
        ("¿Atienden los sábados?", Language.ES),
        ("¿Dónde están ubicados?", Language.ES),
        ("La clínica está cerrada el domingo", Language.ES),
        ("El paciente quiere agendar una cita", Language.ES),
        ("Gracias, hasta luego", Language.ES),
        ("Por favor, envíenme la información", Language.ES),
        ("Buenas tardes, tengo una consulta", Language.ES),
        ("Hello, how much is a cleaning?", Language.EN),
        ("Hello", Language.EN),
        ("Thanks", Language.EN),
        ("Thank you for your help", Language.EN),
        ("I would like to book an appointment", Language.EN),
        ("What are your opening hours?", Language.EN),
        ("Could you send me the price list?", Language.EN),
        ("I need to cancel my appointment", Language.EN),
        ("Hello, I need help with my invoice", Language.EN),
        ("The patient wants to book an appointment", Language.EN),
        ("Where are you located?", Language.EN),
        ("This is a test", Language.EN),
        ("Thanks, see you", Language.EN),
        ("Please confirm my appointment", Language.EN),
        ("Gostaria de saber os horários", Language.OTHER),
        ("Olá, bom dia", Language.OTHER),
        ("Bom dia", Language.OTHER),
        ("Boa tarde", Language.OTHER),
        ("Obrigado pela atenção", Language.OTHER),
        ("Preciso de informações sobre preços", Language.OTHER),
        ("Gostaria de agendar uma consulta", Language.OTHER),
        ("Não sei, obrigado", Language.OTHER),
        ("Você pode me ajudar?", Language.OTHER),
        ("Bonjour, je voudrais prendre rendez-vous", Language.OTHER),
        ("こんにちは", Language.OTHER),
        ("", Language.OTHER),
        ("12345", Language.OTHER),
        ("Hola, how are you?", Language.EN),
    ],
)
def test_detect_language_table(text: str, expected: Language) -> None:
    assert detect_language(text) is expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("¿?", Language.ES),
        ("ñ", Language.ES),
        ("...", Language.OTHER),
        ("HOLA", Language.ES),
        ("HELLO", Language.EN),
    ],
)
def test_short_or_symbolic_inputs(text: str, expected: Language) -> None:
    assert detect_language(text) is expected


@given(st.text())
def test_detect_language_never_raises(text: str) -> None:
    assert detect_language(text) in set(Language)


def test_ambiguous_mixed_text_is_other() -> None:
    assert detect_language("Hello how hola gracias") is Language.OTHER
