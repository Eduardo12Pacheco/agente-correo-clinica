"""Hybrid retrieval: FTS5 + vector KNN fused with RRF (D12, S44)."""

from __future__ import annotations

import re
import sqlite3
from typing import cast

from clinic_email_agent.adapters.rag.rrf import fuse, normalise
from clinic_email_agent.adapters.rag.sqlite_vec_index import (
    build_vector_index,
    vector_backend_available,
)
from clinic_email_agent.application.ports.embeddings import EmbeddingPort
from clinic_email_agent.application.ports.knowledge import Retrieved, Scope, VectorIndexPort
from clinic_email_agent.domain.errors import LlmError

_TOKEN_RE = re.compile(r"\w{3,}", re.UNICODE)
_LIST_LIMIT = 20
_RRF_K = 60


class HybridSearch:
    """FTS5 BM25 and vector KNN fused with Reciprocal Rank Fusion."""

    def __init__(
        self,
        connection: sqlite3.Connection,
        embedder: EmbeddingPort,
        *,
        scope: Scope = "public",
        backend: str | None = None,
    ) -> None:
        if scope not in {"public", "internal"}:
            raise ValueError(f"unknown knowledge scope: {scope!r}")
        self._connection = connection
        self._embedder = embedder
        self._scope = scope
        stored = self._meta()
        self._backend = (
            backend
            or stored.get("backend")
            or ("sqlite-vec" if vector_backend_available(connection) else "brute-force")
        )
        self.degraded = False

    @property
    def scope(self) -> Scope:
        return self._scope

    def search(self, query: str, *, k: int = 5) -> list[Retrieved]:
        """Return up to ``k`` chunks ranked by fused FTS and vector ranks."""
        self.degraded = False
        if k <= 0 or not query.strip():
            return []
        tokens = _tokens(query)
        fts_rows = self._fts(tokens)
        fts_scores = dict(fts_rows)
        vector_scores: dict[int, float] = {}
        try:
            query_vector = self._embedder.embed([query])[0]
            vector_rows = self._vector_index().search(query_vector, k=_LIST_LIMIT)
            vector_scores = dict(vector_rows)
        except (LlmError, ValueError, sqlite3.Error, IndexError):
            self.degraded = True

        fts_ids = [chunk_id for chunk_id, _score in fts_rows]
        vector_ids = sorted(vector_scores, key=vector_scores.__getitem__, reverse=True)
        lists = [ranked for ranked in (fts_ids, vector_ids) if ranked]
        if not lists:
            return []
        fused = fuse(lists, k=_RRF_K)
        normalised = normalise(fused, n_lists=len(lists), k=_RRF_K)
        ranked_ids = sorted(fused, key=lambda chunk_id: fused[chunk_id], reverse=True)[:k]
        details = self._details(ranked_ids)
        results: list[Retrieved] = []
        for chunk_id in ranked_ids:
            detail = details.get(chunk_id)
            if detail is None:
                continue
            scores: dict[str, float] = {"rrf": fused[chunk_id]}
            if chunk_id in fts_scores:
                scores["bm25"] = fts_scores[chunk_id]
            if chunk_id in vector_scores:
                scores["vector"] = vector_scores[chunk_id]
            results.append(
                Retrieved(
                    chunk_id=f"{detail[1]}#{detail[7]}",
                    doc_id=detail[1],
                    title=detail[2],
                    version=detail[3],
                    heading=detail[4],
                    text=detail[5],
                    scope=cast(Scope, detail[6]),
                    scores=scores,
                    norm_rrf=normalised[chunk_id],
                )
            )
        return results

    def _meta(self) -> dict[str, str]:
        try:
            rows = self._connection.execute(
                "SELECT key, value FROM kb_meta WHERE key LIKE ?", (f"%:{self._scope}",)
            ).fetchall()
        except sqlite3.Error:
            return {}
        return {str(key).rsplit(":", 1)[0]: str(value) for key, value in rows}

    def _vector_index(self) -> VectorIndexPort:
        dim = int(self._meta().get("dim", "0") or 0)
        return build_vector_index(
            self._connection,
            scope=self._scope,
            backend=self._backend,
            dim=dim if self._backend == "sqlite-vec" else 0,
        )

    def _fts(self, tokens: list[str]) -> list[tuple[int, float]]:
        if not tokens:
            return []
        expression = " OR ".join(f'"{token}"' for token in tokens[:12])
        rows = self._connection.execute(
            "SELECT kb_fts.rowid, bm25(kb_fts) FROM kb_fts "
            "JOIN kb_chunks AS c ON c.id = kb_fts.rowid "
            "WHERE kb_fts MATCH ? AND kb_fts.scope = ? "
            "ORDER BY bm25(kb_fts) LIMIT ?",
            (expression, self._scope, _LIST_LIMIT),
        ).fetchall()
        return [(int(row[0]), -float(row[1])) for row in rows]

    def _details(
        self, chunk_ids: list[int]
    ) -> dict[int, tuple[str, str, str, int, str, str, str, int]]:
        if not chunk_ids:
            return {}
        placeholders = ",".join("?" for _ in chunk_ids)
        rows = self._connection.execute(
            "SELECT c.id, c.doc_id, d.title, d.version, c.heading, c.text, c.scope, c.ord "
            "FROM kb_chunks AS c JOIN kb_documents AS d ON d.id = c.doc_id "
            f"WHERE c.id IN ({placeholders})",
            tuple(chunk_ids),
        ).fetchall()
        return {
            int(row[0]): (
                str(row[0]),
                str(row[1]),
                str(row[2]),
                int(row[3]),
                str(row[4]),
                str(row[5]),
                str(row[6]),
                int(row[7]),
            )
            for row in rows
        }


class KnowledgeBase:
    """Patient-facing knowledge search; the internal scope is unreachable."""

    def __init__(
        self,
        connection: sqlite3.Connection,
        embedder: EmbeddingPort,
        *,
        scope: str = "public",
        backend: str | None = None,
    ) -> None:
        if scope != "public":
            raise ValueError("KnowledgeBase only exposes the public scope")
        self._search = HybridSearch(connection, embedder, scope="public", backend=backend)

    @property
    def degraded(self) -> bool:
        return self._search.degraded

    def search(self, query: str, *, k: int = 5) -> list[Retrieved]:
        return self._search.search(query, k=k)


class OperatorKnowledge:
    """Operator-only knowledge search over the internal protocol."""

    def __init__(
        self,
        connection: sqlite3.Connection,
        embedder: EmbeddingPort,
        *,
        scope: str = "internal",
        backend: str | None = None,
    ) -> None:
        if scope != "internal":
            raise ValueError("OperatorKnowledge only exposes the internal scope")
        self._search = HybridSearch(connection, embedder, scope="internal", backend=backend)

    @property
    def degraded(self) -> bool:
        return self._search.degraded

    def search(self, query: str, *, k: int = 5) -> list[Retrieved]:
        return self._search.search(query, k=k)


def _tokens(query: str) -> list[str]:
    seen: set[str] = set()
    tokens: list[str] = []
    for token in _TOKEN_RE.findall(query.lower()):
        if token in seen:
            continue
        seen.add(token)
        tokens.append(token)
    return tokens


__all__ = ["HybridSearch", "KnowledgeBase", "OperatorKnowledge"]
