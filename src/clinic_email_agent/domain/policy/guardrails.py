"""Deterministic safety guardrails: emergencies, medical advice, P3 and privacy.

These checks override the LLM (S26, S27): a matching emergency always takes the
urgent path even when the model answers something else, and clinical-record or
privacy requests are routed to a human with a fixed template.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from clinic_email_agent.domain.textfold import fold_text

__all__ = [
    "GuardrailHit",
    "detect_emergency",
    "detect_medical_advice",
    "detect_p3_request",
    "detect_privacy_request",
]

_MAX_EVIDENCE = 80

_EMERGENCY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("bleeding", re.compile(r"sangrado (?:abundante|que no para|incontrolable)")),
    ("bleeding_uncontrolled", re.compile(r"no (?:para|deja) de sangrar")),
    (
        "swelling_fever",
        re.compile(r"hinchazon.{0,60}fiebre|fiebre.{0,60}hinchazon"),
    ),
    (
        "trauma",
        re.compile(
            r"(?:golpe|traumatismo|caida|accidente).{0,60}(?:diente|boca|mandibula|muela)"
            r"|(?:diente|boca).{0,40}(?:golpe|traumatismo)"
        ),
    ),
    (
        "broken_tooth",
        re.compile(
            r"diente (?:roto|partido|fracturado).{0,60}dolor (?:intenso|fuerte|insoportable)"
        ),
    ),
    ("breathing", re.compile(r"dificultad para respirar|no puedo respirar|me ahogo")),
)

_MEDICAL_ADVICE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"que (?:medicamento|pastilla|analgesico|antiinflamatorio|antibiotico)"
        r"|puedo tomar (?:alguna |una )?"
        r"(?:pastilla|medicamento|analgesico|antiinflamatorio|ibuprofeno|paracetamol)"
    ),
    re.compile(r"(?:debo|puedo) tomar\b"),
    re.compile(r"que (?:tomo|hago) (?:para|con) el dolor"),
    re.compile(
        r"que me recomienda.{0,40}(?:dolor|duele|muela|diente|encia|inflamacion|infeccion|fiebre)"
    ),
    re.compile(r"es (?:normal|grave|peligroso) que"),
    re.compile(
        r"que (?:opina|piensa).{0,60}(?:imagen|foto|radiografia|diente|muela|boca)"
        r"|se ve algo (?:mal|raro)"
    ),
    re.compile(r"recet(?:a|ame|arme)|me (?:da|puede dar) (?:algo|un remedio)"),
)

_P3_NOUN_PATTERN = re.compile(
    r"historia clinica|historial clinico|expediente|radiografia|radiografias|diagnostico"
    r"|odontograma|informe medico|alergias|plan de tratamiento|resultados clinicos"
    r"|medical record|clinical history|x-?ray|diagnosis|treatment plan|allergies"
)

_P3_VERB_PATTERN = re.compile(
    r"envien|envie|enviame|enviar|necesito|quiero|solicito|adjunt|mandame|comparta"
    r"|dime|cuales son|acceso a|revisar|send|need|want|request|share|tell me"
)

_PRIVACY_PATTERN = re.compile(
    r"lopdp|proteccion de datos|eliminar mis datos|eliminacion de (?:mis )?datos"
    r"|borrar mis datos|suprim|supres|rectific|derecho de acceso|acceso a (?:mis )?datos"
    r"|mis datos personales|privacidad"
)


@dataclass(frozen=True)
class GuardrailHit:
    """A deterministic guardrail match with its stable code and short evidence."""

    code: str
    evidence: str


def _hit(code: str, text: str, start: int, end: int) -> GuardrailHit:
    evidence = " ".join(text[start:end].split())[:_MAX_EVIDENCE]
    return GuardrailHit(code=code, evidence=evidence)


def detect_emergency(text: str) -> GuardrailHit | None:
    """Return the first emergency match, or ``None`` for ordinary questions."""
    folded = fold_text(text)
    for code, pattern in _EMERGENCY_PATTERNS:
        match = pattern.search(folded)
        if match is not None:
            return _hit(code, text, match.start(), match.end())
    return None


def detect_medical_advice(text: str) -> GuardrailHit | None:
    """Detect a request for a diagnosis, a prescription or a drug recommendation."""
    folded = fold_text(text)
    for pattern in _MEDICAL_ADVICE_PATTERNS:
        match = pattern.search(folded)
        if match is not None:
            return _hit("medical_advice_request", text, match.start(), match.end())
    return None


def detect_p3_request(text: str) -> GuardrailHit | None:
    """Detect a request for clinical records (P3) that must never be answered."""
    folded = fold_text(text)
    noun = _P3_NOUN_PATTERN.search(folded)
    if noun is None or _P3_VERB_PATTERN.search(folded) is None:
        return None
    return _hit("p3_request", text, noun.start(), noun.end())


def detect_privacy_request(text: str) -> GuardrailHit | None:
    """Detect an exercise of LOPDP rights (access, rectification or erasure)."""
    folded = fold_text(text)
    match = _PRIVACY_PATTERN.search(folded)
    if match is None:
        return None
    return _hit("privacy_request", text, match.start(), match.end())
