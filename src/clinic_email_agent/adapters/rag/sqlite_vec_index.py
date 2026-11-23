"""sqlite-vec vector index (D12, D13)."""

from __future__ import annotations

import math
import sqlite3
from collections.abc import Sequence

from clinic_email_agent.application.ports.knowledge import Scope, VectorIndexPort

SCOPES: frozenset[str] = frozenset({"public", "internal"})


def normalise(vector: Sequence[float]) -> list[float]:
    """L2-normalise a vector so L2 ranking equals cosine ranking."""
    values = [float(value) for value in vector]
    norm = math.sqrt(sum(value * value for value in values))
    if norm == 0.0:
        return values
    return [value / norm for value in values]


def table_name(scope: Scope) -> str:
    """Return the per-scope sqlite-vec table name."""
    if scope not in SCOPES:
        raise ValueError(f"unknown knowledge scope: {scope!r}")
    return f"kb_vec_{scope}"


def vector_backend_available(connection: sqlite3.Connection) -> bool:
    """Return whether the loaded SQLite connection can use ``vec0``."""
    try:
        connection.execute("SELECT vec_version()").fetchone()
    except sqlite3.Error:
        return False
    return True


class SqliteVecIndex:
    """``vec0`` virtual table for one scope."""

    def __init__(self, connection: sqlite3.Connection, scope: Scope) -> None:
        self._connection = connection
        self._scope = scope
        self._table = table_name(scope)
        self._dim = 0

    @property
    def kind(self) -> str:
        return "sqlite-vec"

    @property
    def dim(self) -> int:
        return self._dim

    def ensure(self, dim: int) -> None:
        if dim <= 0:
            raise ValueError("vector dimension must be positive")
        row = self._connection.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (self._table,)
        ).fetchone()
        if row is not None and f"float[{dim}]" not in str(row[0]):
            self._connection.execute(f"DROP TABLE {self._table}")
            row = None
        if row is None:
            self._connection.execute(
                f"CREATE VIRTUAL TABLE {self._table} USING vec0(embedding float[{dim}])"
            )
        self._dim = dim

    def upsert(self, chunk_id: int, vector: Sequence[float]) -> None:
        import sqlite_vec  # noqa: PLC0415 - optional native extension (D13)

        payload = sqlite_vec.serialize_float32(normalise(vector))
        self._connection.execute(f"DELETE FROM {self._table} WHERE rowid = ?", (chunk_id,))
        self._connection.execute(
            f"INSERT INTO {self._table}(rowid, embedding) VALUES (?, ?)",
            (chunk_id, payload),
        )
        if not self._dim:
            self._dim = len(vector)

    def delete(self, chunk_ids: Sequence[int]) -> None:
        if not chunk_ids:
            return
        placeholders = ",".join("?" for _ in chunk_ids)
        self._connection.execute(
            f"DELETE FROM {self._table} WHERE rowid IN ({placeholders})",
            tuple(chunk_ids),
        )

    def reset(self) -> None:
        self._connection.execute(f"DROP TABLE IF EXISTS {self._table}")
        self._dim = 0

    def search(self, vector: Sequence[float], *, k: int) -> list[tuple[int, float]]:
        import sqlite_vec  # noqa: PLC0415 - optional native extension (D13)

        if k <= 0:
            return []
        payload = sqlite_vec.serialize_float32(normalise(vector))
        rows = self._connection.execute(
            f"SELECT rowid, distance FROM {self._table} "
            "WHERE embedding MATCH ? ORDER BY distance LIMIT ?",
            (payload, k),
        ).fetchall()
        results: list[tuple[int, float]] = []
        for chunk_id, distance in rows:
            similarity = 1.0 - (float(distance) ** 2) / 2.0
            results.append((int(chunk_id), min(1.0, max(0.0, similarity))))
        return results

    def count(self) -> int:
        try:
            row = self._connection.execute(f"SELECT COUNT(*) FROM {self._table}").fetchone()
        except sqlite3.OperationalError:
            return 0
        return int(row[0]) if row else 0


def build_vector_index(
    connection: sqlite3.Connection,
    *,
    scope: Scope,
    backend: str,
    dim: int = 0,
) -> VectorIndexPort:
    """Build the requested backend and create its storage when ``dim`` is known."""
    if backend == "sqlite-vec":
        vec_index = SqliteVecIndex(connection, scope)
        if dim:
            vec_index.ensure(dim)
        return vec_index
    if backend == "brute-force":
        from clinic_email_agent.adapters.rag.bruteforce_index import (  # noqa: PLC0415
            BruteForceVectorIndex,
        )

        brute_index = BruteForceVectorIndex(connection, scope)
        brute_index.ensure(dim or 1)
        return brute_index
    raise ValueError(f"unknown vector backend: {backend!r}")


__all__ = [
    "SCOPES",
    "SqliteVecIndex",
    "build_vector_index",
    "normalise",
    "table_name",
    "vector_backend_available",
]
