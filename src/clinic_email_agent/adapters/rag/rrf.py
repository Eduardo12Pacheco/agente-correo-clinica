"""Reciprocal Rank Fusion used by hybrid retrieval (D12)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

DEFAULT_K = 60


def fuse(ranked_lists: Sequence[Sequence[int]], *, k: int = DEFAULT_K) -> dict[int, float]:
    """Fuse ranked id lists: ``score = sum(1 / (k + rank))`` per list."""
    scores: dict[int, float] = {}
    for ranked in ranked_lists:
        seen: set[int] = set()
        rank = 0
        for item in ranked:
            if item in seen:
                continue
            seen.add(item)
            rank += 1
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return scores


def normalise(
    scores: Mapping[int, float],
    *,
    n_lists: int,
    k: int = DEFAULT_K,
) -> dict[int, float]:
    """Normalise RRF scores against the best possible score and clip at 1.0."""
    if not scores or n_lists <= 0:
        return {}
    denominator = n_lists / (k + 1)
    return {item: min(1.0, score / denominator) for item, score in scores.items()}


__all__ = ["DEFAULT_K", "fuse", "normalise"]
