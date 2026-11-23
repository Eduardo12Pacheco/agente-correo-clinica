"""Pure-Python brute-force vector index used when sqlite-vec cannot load (D13)."""

from __future__ import annotations

import sqlite3
import struct
from collections.abc import Sequence

from clinic_email_agent.adapters.rag.sqlite_vec_index import normalise
from clinic_email_agent.application.ports.knowledge import Scope

TABLE = "kb_vectors"


class BruteForceVectorIndex:
    """Vectors stored as float32 BLOBs and ranked by cosine similarity."""

    def __init__(self, connection: sqlite3.Connection, scope: Scope) -> None:
        self._connection = connection
        self._scope = scope
        self._dim = 0

    @property
    def kind(self) -> str:
        return "brute-force"

    @property
    def dim(self) -> int:
        return self._dim

    def ensure(self, dim: int) -> None:
        if dim <= 0:
            raise ValueError("vector dimension must be positive")
        self._connection.execute(
            f"CREATE TABLE IF NOT EXISTS {TABLE} ("
            "chunk_id INTEGER PRIMARY KEY, "
            "scope TEXT NOT NULL, "
            "dim INTEGER NOT NULL, "
            "embedding BLOB NOT NULL)"
        )
        self._connection.execute(f"CREATE INDEX IF NOT EXISTS ix_{TABLE}_scope ON {TABLE}(scope)")
        self._dim = dim

    def upsert(self, chunk_id: int, vector: Sequence[float]) -> None:
        values = normalise(vector)
        payload = struct.pack(f"<{len(values)}f", *values)
        if not self._dim:
            self._dim = len(values)
        self._connection.execute(
            f"INSERT OR REPLACE INTO {TABLE}(chunk_id, scope, dim, embedding) VALUES (?, ?, ?, ?)",
            (chunk_id, self._scope, len(values), payload),
        )

    def delete(self, chunk_ids: Sequence[int]) -> None:
        if not chunk_ids:
            return
        placeholders = ",".join("?" for _ in chunk_ids)
        self._connection.execute(
            f"DELETE FROM {TABLE} WHERE chunk_id IN ({placeholders})",
            tuple(chunk_ids),
        )

    def reset(self) -> None:
        self._connection.execute(f"DELETE FROM {TABLE} WHERE scope = ?", (self._scope,))

    def search(self, vector: Sequence[float], *, k: int) -> list[tuple[int, float]]:
        if k <= 0:
            return []
        query = normalise(vector)
        rows = self._connection.execute(
            f"SELECT chunk_id, dim, embedding FROM {TABLE} WHERE scope = ?", (self._scope,)
        ).fetchall()
        scored: list[tuple[int, float]] = []
        for chunk_id, dim, blob in rows:
            stored = struct.unpack(f"<{int(dim)}f", blob)
            score = sum(left * right for left, right in zip(query, stored, strict=False))
            scored.append((int(chunk_id), max(0.0, min(1.0, score))))
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:k]

    def count(self) -> int:
        row = self._connection.execute(
            f"SELECT COUNT(*) FROM {TABLE} WHERE scope = ?", (self._scope,)
        ).fetchone()
        return int(row[0]) if row else 0


__all__ = ["TABLE", "BruteForceVectorIndex"]
