"""Deterministic language detection for Spanish, English and other (S23)."""

from __future__ import annotations

import re

from clinic_email_agent.domain.enums import Language

_MIN_CONFIDENT_SCORE = 2
_MIN_SPANISH_SCORE = 1

_TOKEN_RE = re.compile(r"\w+", re.UNICODE)
_SPANISH_MARKS = frozenset("¿¡ñáéíóú")
_ENGLISH_CORE = frozenset(
    {"the", "is", "are", "what", "how", "where", "when", "which", "who", "why"}
)
_ENGLISH_MARKERS = ("hello", "hi", "thanks", "please", "regards")
_SPANISH_MARKERS = ("hola", "buenos", "gracias", "saludos")
_PORTUGUESE_MARKERS = ("não", "você", "obrigado", "gostaria")

ES_STOPWORDS = frozenset(
    """
    el la los las un una unos unas de del que y en por para con sin al se su sus
    mi mis tu tus es son está están hay como más pero si no lo le les me te nos
    os muy este esta estos estas ese esa esos esas cuando donde porque sobre
    entre hasta desde también ya solo todo toda todos todas otro otra hacer puede
    puedo quiero necesito tengo tiene favor gracias hola buenos buenas días tardes
    noches saludos cordialmente atentamente cita citas horario horarios precio
    precios cuánto cuesta cobran tarifa limpieza dental atención consulta paciente
    pacientes factura seguro seguros reembolso odontología clínica doctora doctor
    urdesa samborondón sábado sábados domingo lunes martes miércoles jueves viernes
    mañana tarde noche año mes semana información ubicación dirección teléfono
    correo enviar enviarles solicito quisiera podría pueden atienden abren cierran
    llego llegar costo valor lista nueva nuevo primera primera
    """.split()
)

EN_STOPWORDS = frozenset(
    """
    the and to of in is are was were be been being have has had do does did will
    would can could should may might must not no for with about from this that
    these those i you he she it we they me my your our their please hello hi
    thanks thank appointment appointments price prices cost how much what when
    where which who why cleaning dental clinic hour hours open opening booking
    book schedule insurance invoice urgent help need needs send list located
    patient patients confirm test see a an or if at by on as there here would
    like want wants can't cannot could you'll i'm
    """.split()
)

PT_STOPWORDS = frozenset(
    """
    o a os as um uma de do da dos das em no na por para com que e é são está eu
    você gostaria obrigado obrigada olá bom boa dia tarde noite horário horários
    preço preços quanto custa limpeza dental agendar consulta seguro reembolso
    favor não sim muito mais como onde quando qual preciso sobre informações
    atenção pela pode ajudar sei funcionamento qual
    """.split()
)


def _score_spanish(tokens: set[str], text: str) -> int:
    score = sum(1 for token in tokens if token in ES_STOPWORDS)
    if any(character in text for character in _SPANISH_MARKS):
        score += 2
    score += sum(1 for marker in _SPANISH_MARKERS if marker in tokens)
    return score


def _score_english(tokens: set[str]) -> int:
    score = sum(1 for token in tokens if token in EN_STOPWORDS)
    if tokens & _ENGLISH_CORE:
        score += 2
    score += sum(1 for marker in _ENGLISH_MARKERS if marker in tokens)
    return score


def _score_portuguese(tokens: set[str], text: str) -> int:
    score = sum(1 for token in tokens if token in PT_STOPWORDS)
    if any(character in text for character in "ãõç"):
        score += 2
    score += 2 * sum(1 for marker in _PORTUGUESE_MARKERS if marker in tokens)
    return score


def detect_language(text: str) -> Language:
    """Classify ``text`` as Spanish, English or other (default ``other``)."""
    lowered = text.lower()
    tokens = set(_TOKEN_RE.findall(lowered))
    score_es = _score_spanish(tokens, lowered)
    score_en = _score_english(tokens)
    score_pt = _score_portuguese(tokens, lowered)

    scores = {Language.ES: score_es, Language.EN: score_en, Language.OTHER: score_pt}
    best_score = max(scores.values())
    if best_score < _MIN_CONFIDENT_SCORE:
        return Language.ES if score_es >= _MIN_SPANISH_SCORE else Language.OTHER

    winners = [language for language, score in scores.items() if score == best_score]
    if len(winners) > 1:
        return Language.ES if Language.ES in winners else Language.OTHER

    winner = winners[0]
    runner_up = max(score for language, score in scores.items() if language is not winner)
    if best_score < 1.5 * runner_up:
        return Language.OTHER
    if winner is Language.ES:
        return Language.ES
    if winner is Language.EN:
        return Language.EN
    return Language.OTHER
