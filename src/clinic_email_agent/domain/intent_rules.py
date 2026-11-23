"""Deterministic rule-based intent classifier and confidence source (D26, S24).

The lexicons are Spanish-first with English fallbacks, matched over accent- and
case-folded text. A winner needs a minimum score and a minimum margin over the
runner-up; otherwise the classifier abstains and the pipeline falls back to the
LLM or to ``otro`` with ``low_confidence``.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field

from clinic_email_agent.domain.enums import Intent
from clinic_email_agent.domain.policy.guardrails import detect_emergency
from clinic_email_agent.domain.textfold import fold_text

__all__ = ["Lexicon", "RuleIntentClassifier", "RuleResult", "needs_personal_data"]

_MIN_SCORE = 1.0
_MIN_MARGIN = 0.5
_EMERGENCY_WEIGHT = 2.0

# (compiled pattern, weight); each pattern contributes at most once per text.
Lexicon = dict[Intent, list[tuple[re.Pattern[str], float]]]

_LEXICON: Lexicon = {
    Intent.PRECIOS: [
        (re.compile(r"\bprecios?\b"), 1.0),
        (re.compile(r"\bcuanto (?:cuesta|vale|cobran)\b"), 1.0),
        (re.compile(r"\bcuesta\b"), 1.0),
        (re.compile(r"\bcosto\b"), 1.0),
        (re.compile(r"\btarifa\b"), 1.0),
        (re.compile(r"\bvalor de\b"), 1.0),
        (re.compile(r"\blista de precios\b"), 1.0),
        (re.compile(r"\bpresupuesto\b"), 1.0),
        (re.compile(r"\bcobran\b"), 1.0),
        (re.compile(r"\d+(?:[.,]\d{2})?\s*(?:dolares|usd)\b|\$\s?\d"), 0.5),
        (re.compile(r"\bhow much\b"), 1.0),
        (re.compile(r"\bprices?\b"), 1.0),
        (re.compile(r"\bcost\b"), 1.0),
    ],
    Intent.INFORMACION_GENERAL: [
        (re.compile(r"\bhorarios?\b|atienden|abren|cierran"), 1.0),
        (
            re.compile(
                r"\bdonde (?:estan|queda)\b|\bdireccion\b|\bcomo llego\b|\bubicacion\b|\bsede\b"
            ),
            1.0,
        ),
        (re.compile(r"\bestacionamiento\b"), 1.0),
        (
            re.compile(
                r"\bpreparacion\b|\bantes de (?:la|mi)\b|\bcuidados\b"
                r"|\bdespues de (?:la|mi)\b|\bque debo hacer\b"
            ),
            1.0,
        ),
        (
            re.compile(r"\bedad\b|\baceptan (?:tarjeta|efectivo)\b|\bformas de pago\b"),
            1.0,
        ),
        (
            re.compile(
                r"\bhours?\b|\bopen(?:ing)?\b|\baddress\b|\bwhere are you\b|\bdirections\b"
                r"|\bpayment methods\b|\bpreparation\b|\baftercare\b"
            ),
            1.0,
        ),
    ],
    Intent.SEGUROS_REEMBOLSO: [
        (
            re.compile(
                r"\bseguros?\b|\baseguradora\b|\bpoliza\b|\bcobertura\b"
                r"|\bseguros andinos\b|\bsalud pacifico\b|\breembolso\b"
            ),
            1.0,
        ),
        (
            re.compile(r"\binsurance\b|\breimbursement\b|\bcoverage\b|\bclaim\b"),
            1.0,
        ),
    ],
    Intent.AGENDAR: [
        (
            re.compile(
                r"\bagendar\b|\breservar\b|\bdisponibilidad\b|\bturno\b"
                r"|\bsacar cita\b|\bpedir (?:una )?cita\b"
            ),
            1.0,
        ),
        (re.compile(r"\bquiero (?:una )?cita\b|\bnecesito (?:una )?cita\b"), 1.0),
        (re.compile(r"\bbook\b|\bappointment\b|\bschedule\b"), 1.0),
    ],
    Intent.REPROGRAMAR: [
        (
            re.compile(
                r"\breprogramar\b|\breprogramacion\b|\bcambiar (?:mi|la) cita\b"
                r"|\bmover (?:mi|la) cita\b|\botra fecha\b|\botro dia\b"
                r"|\badelantar\b|\bposponer\b"
            ),
            1.2,
        ),
        (
            re.compile(r"\breschedule\b|\bchange my appointment\b|\bmove my appointment\b"),
            1.2,
        ),
        (re.compile(r"\breschedule (?:my |the )?appointment\b"), 1.2),
    ],
    Intent.CANCELAR: [
        (
            re.compile(r"\bcancelar\b|\banular\b|\bya no (?:podre|puedo) asistir\b|\bcancel\b"),
            1.2,
        ),
        (re.compile(r"\bcancel (?:my |the )?appointment\b"), 1.2),
    ],
    Intent.FACTURA: [
        (
            re.compile(
                r"\bfacturas?\b|\bcomprobante\b|\bruc\b"
                r"|\bdatos de facturacion\b|\bnota de credito\b"
            ),
            1.2,
        ),
        (re.compile(r"\binvoice\b|\breceipt\b|\bbilling\b"), 1.2),
    ],
    Intent.QUEJA: [
        (
            re.compile(
                r"\bqueja\b|\breclamo\b|\bmolest[oa]\b|\binaceptable\b|\bpesim[oa]\b"
                r"|\bmal servicio\b|\bmala atencion\b|\bno estoy conforme\b"
                r"|\bdenuncia\b|\bdefensoria\b|\bexijo\b"
            ),
            1.2,
        ),
        (
            re.compile(r"\bcomplaint\b|\bunacceptable\b|\bterrible service\b|\brude\b"),
            1.2,
        ),
    ],
    Intent.PRIVACIDAD_LOPDP: [
        (
            re.compile(
                r"\blopdp\b|\bproteccion de datos\b|\beliminar mis datos\b"
                r"|\beliminacion de (?:mis )?datos\b|\bborrar mis datos\b"
                r"|\bsuprim|\bsupres|\brectific|\bderecho de acceso\b"
                r"|\bhistoria clinica\b|\bhistorial\b|\bradiograf|\bdiagnostico\b"
                r"|\balergias registradas\b|\bmis datos personales\b|\bprivacidad\b"
            ),
            1.2,
        ),
        (
            re.compile(
                r"\bmedical record\b|\bclinical history\b|\bx-?ray\b"
                r"|\bdiagnosis\b|\bprivacy\b"
            ),
            1.2,
        ),
    ],
    Intent.EMERGENCIA: [],
}

_NEEDS_PERSONAL_DATA_RE = re.compile(
    r"\bmi cita\b|\bmis citas\b|\bmi factura\b|\bmis datos\b|\bmi historial\b"
    r"|\bmi tratamiento\b|\bmi proxima\b|\bcuando es mi\b"
    r"|\bmi reembolso\b|\bmi pago\b|\bmi paciente\b|\bmis pacientes\b|\breembolso de mi seguro\b"
    r"|\bmy appointment\b|\bmy invoice\b|\bmy data\b|\bmy patient\b"
)


class RuleResult(BaseModel):
    """Outcome of the deterministic classifier; ``label`` is ``None`` on abstention."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    label: Intent | None
    score: float = Field(ge=0.0)
    hits: list[str] = Field(default_factory=list)


class RuleIntentClassifier:
    """Weighted regex lexicon; order-independent and deterministic."""

    def __init__(self, lexicon: Lexicon | None = None) -> None:
        self._lexicon = lexicon if lexicon is not None else _LEXICON

    def scores(self, text: str) -> dict[Intent, float]:
        """Return the summed weight per intent (each pattern counted once)."""
        folded = fold_text(text)
        scores: dict[Intent, float] = {}
        for intent, patterns in self._lexicon.items():
            total = 0.0
            for pattern, weight in patterns:
                if pattern.search(folded) is not None:
                    total += weight
            if total:
                scores[intent] = total
        emergency = detect_emergency(text)
        if emergency is not None:
            scores[Intent.EMERGENCIA] = scores.get(Intent.EMERGENCIA, 0.0) + _EMERGENCY_WEIGHT
        return scores

    def classify(self, text: str) -> RuleResult:
        """Return the winning intent, its score and the matched pattern sources."""
        scores = self.scores(text)
        if not scores:
            return RuleResult(label=None, score=0.0, hits=[])
        ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        top_intent, top_score = ranked[0]
        second_score = ranked[1][1] if len(ranked) > 1 else 0.0
        if top_score < _MIN_SCORE or top_score - second_score < _MIN_MARGIN:
            return RuleResult(label=None, score=top_score, hits=[])
        hits = self._hits(text, top_intent)
        return RuleResult(label=top_intent, score=top_score, hits=hits)

    def _hits(self, text: str, intent: Intent) -> list[str]:
        folded = fold_text(text)
        if intent is Intent.EMERGENCIA:
            emergency = detect_emergency(text)
            return ["emergency"] if emergency is not None else []
        return [
            pattern.pattern
            for pattern, _ in self._lexicon[intent]
            if pattern.search(folded) is not None
        ]


def needs_personal_data(text: str) -> bool:
    """Return whether the message refers to the sender's own personal records."""
    return _NEEDS_PERSONAL_DATA_RE.search(fold_text(text)) is not None
