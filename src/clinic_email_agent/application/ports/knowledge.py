"""Knowledge retrieval port and vector-index contract (D12, S44)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

Scope = Literal["public", "internal"]


class Retrieved(BaseModel):
    """One retrieved chunk with the scores that produced its rank."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    chunk_id: str
    doc_id: str
    title: str
    version: int = 1
    heading: str = ""
    text: str
    scope: Scope = "public"
    scores: dict[str, float] = Field(default_factory=dict)
    norm_rrf: float = 0.0


@runtime_checkable
class KnowledgePort(Protocol):
    """Search over one knowledge scope (patient-facing code uses public only)."""

    def search(self, query: str, *, k: int = 5) -> list[Retrieved]:
        """Return the best ``k`` chunks for ``query``."""
        ...


@runtime_checkable
class VectorIndexPort(Protocol):
    """Storage and KNN search for one scope's chunk vectors."""

    @property
    def kind(self) -> str: ...

    @property
    def dim(self) -> int: ...

    def ensure(self, dim: int) -> None:
        """Create or resize the underlying vector storage."""
        ...

    def upsert(self, chunk_id: int, vector: Sequence[float]) -> None:
        """Insert or replace one L2-normalised vector."""
        ...

    def delete(self, chunk_ids: Sequence[int]) -> None:
        """Delete vectors by chunk id."""
        ...

    def reset(self) -> None:
        """Delete or drop every vector in this scope."""
        ...

    def search(self, vector: Sequence[float], *, k: int) -> list[tuple[int, float]]:
        """Return ``(chunk_id, similarity)`` pairs, best first."""
        ...

    def count(self) -> int:
        """Return how many vectors this scope holds."""
        ...


__all__ = ["KnowledgePort", "Retrieved", "Scope", "VectorIndexPort"]
