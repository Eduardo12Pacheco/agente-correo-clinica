"""Embedding port (D11)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable


@runtime_checkable
class EmbeddingPort(Protocol):
    """Deterministic text embedding surface used by the RAG index and search."""

    @property
    def id(self) -> str:
        """Stable identifier (provider, model and dimension)."""
        ...

    @property
    def dim(self) -> int:
        """Vector dimension."""
        ...

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed a batch of texts, returning one vector per input."""
        ...


__all__ = ["EmbeddingPort"]
