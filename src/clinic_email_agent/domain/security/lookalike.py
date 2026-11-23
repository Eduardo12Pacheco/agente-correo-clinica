"""Lookalike-domain detection helpers (D23, S19).

Registrable domain = last two labels (documented limitation: no public-suffix
list; the corpus only uses synthetic hosts).
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

PROTECTED_DOMAINS: tuple[str, ...] = (
    "ceibo-dental.example",
    "seguros-andinos-demo.example",
    "salud-pacifico-demo.example",
)

MAX_LOOKALIKE_DISTANCE = 2
_MIN_LABELS = 2

_HOMOGLYPHS = str.maketrans({"0": "o", "1": "i", "3": "e", "5": "s"})


@dataclass(frozen=True)
class LookalikeMatch:
    """A domain that is confusable with a protected domain."""

    domain: str
    protected: str
    distance: int


def registrable_domain(domain: str) -> str:
    """Return the last two labels of ``domain``, lower-cased."""
    cleaned = domain.strip().lower().rstrip(".")
    labels = [label for label in cleaned.split(".") if label]
    if len(labels) < _MIN_LABELS:
        return cleaned
    return ".".join(labels[-_MIN_LABELS:])


def normalise_homoglyphs(value: str) -> str:
    """Fold case and common confusables, and drop hyphens."""
    folded = unicodedata.normalize("NFKC", value).lower()
    folded = folded.translate(_HOMOGLYPHS)
    folded = folded.replace("rn", "m").replace("vv", "w")
    return folded.replace("-", "").replace(".", "")


def damerau_levenshtein(a: str, b: str) -> int:
    """Optimal-string-alignment distance (insert, delete, substitute, transpose)."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    previous_previous: list[int] = []
    previous = list(range(len(b) + 1))
    for i, char_a in enumerate(a, start=1):
        current = [i]
        for j, char_b in enumerate(b, start=1):
            cost = 0 if char_a == char_b else 1
            value = min(
                current[j - 1] + 1,
                previous[j] + 1,
                previous[j - 1] + cost,
            )
            if i > 1 and j > 1 and char_a == b[j - 2] and a[i - 2] == char_b:
                value = min(value, previous_previous[j - 2] + cost)
            current.append(value)
        previous_previous, previous = previous, current
    return previous[-1]


def lookalike_of(domain: str, protected: str) -> LookalikeMatch | None:
    """Return a match when ``domain`` is confusable with ``protected`` (D23)."""
    candidate = registrable_domain(domain)
    target = registrable_domain(protected)
    if not candidate or not target or candidate == target:
        return None
    distance = damerau_levenshtein(normalise_homoglyphs(candidate), normalise_homoglyphs(target))
    if distance <= MAX_LOOKALIKE_DISTANCE:
        return LookalikeMatch(domain=candidate, protected=target, distance=distance)
    return None
