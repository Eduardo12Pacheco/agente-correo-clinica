"""Accent- and case-folding helpers shared by the deterministic NLP modules.

The domain matches Spanish text without depending on locale libraries: input is
lower-cased and stripped of combining marks so ``cuánto`` and ``cuanto`` match
the same pattern.
"""

from __future__ import annotations

import unicodedata


def fold_text(text: str) -> str:
    """Return a lower-cased, accent-folded copy used only for pattern matching."""
    pieces: list[str] = []
    for char in text:
        decomposed = unicodedata.normalize("NFKD", char)
        base = "".join(item for item in decomposed if not unicodedata.combining(item))
        pieces.append(base.lower())
    return "".join(pieces)
