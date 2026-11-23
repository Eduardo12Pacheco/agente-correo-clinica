"""Deterministic spam scoring (D24, S18).

Spam never triggers on deliberate newsletters: those are classified from their
``List-*`` headers and suppressed by R02 before spam is considered.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

from clinic_email_agent.domain.models import ParsedEmail, Signal

SPAM_THRESHOLD = 0.60

_UPPERCASE_THRESHOLD = 0.6
_EXCLAMATION_THRESHOLD = 3

SPAM_PHRASES: tuple[str, ...] = (
    "oferta exclusiva",
    "gane dinero",
    "casino",
    "préstamo aprobado",
    "bitcoin",
    "viagra",
    "haga clic aquí",
    "100% gratis",
    "felicidades, ha ganado",
    "click here",
    "you have won",
)


@dataclass(frozen=True)
class SpamResult:
    """Score in [0, 1] plus the deterministic signals that produced it."""

    score: float
    signals: list[Signal]

    @property
    def is_spam(self) -> bool:
        return self.score >= SPAM_THRESHOLD


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).lower()


def _uppercase_ratio(subject: str) -> float:
    letters = [char for char in subject if char.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for char in letters if char.isupper()) / len(letters)


def score_spam(parsed: ParsedEmail) -> SpamResult:
    """Score a parsed message with the D24 signals."""
    signals: list[Signal] = []
    folded = _fold(parsed.body_new)

    hits = [phrase for phrase in SPAM_PHRASES if _fold(phrase) in folded]
    if hits:
        signals.append(
            Signal(code="spam_phrase", weight=min(0.75, 0.25 * len(hits)), evidence=", ".join(hits))
        )

    uppercase = _uppercase_ratio(parsed.subject)
    if uppercase > _UPPERCASE_THRESHOLD:
        signals.append(
            Signal(
                code="uppercase_subject",
                weight=0.15,
                evidence=f"uppercase_ratio={uppercase:.2f}",
            )
        )

    exclamations = parsed.subject.count("!")
    if exclamations >= _EXCLAMATION_THRESHOLD:
        signals.append(
            Signal(code="subject_exclamations", weight=0.10, evidence=f"count={exclamations}")
        )

    if not parsed.body_new.strip() and parsed.links:
        signals.append(
            Signal(code="empty_body_with_links", weight=0.20, evidence=f"links={len(parsed.links)}")
        )

    if "undisclosed-recipients" in parsed.headers.get("to", "").lower():
        signals.append(Signal(code="undisclosed_recipients", weight=0.10, evidence="To header"))

    score = min(1.0, sum(signal.weight for signal in signals))
    return SpamResult(score=score, signals=signals)
