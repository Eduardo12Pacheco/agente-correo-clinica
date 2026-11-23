"""Incremental knowledge-base indexing over FTS5 and a vector backend (D12)."""

from __future__ import annotations

import contextlib
import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime

from clinic_email_agent.adapters.rag.bruteforce_index import BruteForceVectorIndex
from clinic_email_agent.adapters.rag.chunker import Chunk, KbDocument
from clinic_email_agent.adapters.rag.sqlite_vec_index import (
    SqliteVecIndex,
    build_vector_index,
    vector_backend_available,
)
from clinic_email_agent.application.ports.embeddings import EmbeddingPort
from clinic_email_agent.application.ports.knowledge import Scope, VectorIndexPort
from clinic_email_agent.domain.errors import ClassificationMismatch

SCOPES: tuple[Scope, Scope] = ("public", "internal")
_WRITE_LOCK = "BEGIN IMMEDIATE"

_FTS_SQL = (
    "CREATE VIRTUAL TABLE IF NOT EXISTS kb_fts USING fts5("
    "text, heading, scope UNINDEXED, tokenize='unicode61 remove_diacritics 2')"
)


class RagIndexer:
    """Store chunks, FTS rows and vectors, re-embedding only changed documents."""

    def __init__(
        self,
        connection: sqlite3.Connection,
        embedder: EmbeddingPort,
        *,
        backend: str | None = None,
    ) -> None:
        self._connection = connection
        self._embedder = embedder
        self._backend = backend or (
            "sqlite-vec" if vector_backend_available(connection) else "brute-force"
        )
        if self._backend not in {"sqlite-vec", "brute-force"}:
            raise ValueError(f"unknown vector backend: {self._backend!r}")

    @property
    def backend(self) -> str:
        return self._backend

    def index(
        self,
        documents: Sequence[KbDocument],
        *,
        scope: Scope = "public",
        embedder: EmbeddingPort | None = None,
    ) -> int:
        """Index ``documents`` into ``scope`` and return its total chunk count."""
        selected = self._validate(documents, scope)
        active = embedder or self._embedder
        self._connection.execute(_FTS_SQL)
        stored = self.meta(scope)
        changed, rebuild = self._changes(selected, scope, active, stored)
        if not changed:
            self._write_meta(scope, active, dim=int(stored.get("dim", "0") or 0))
            self._connection.commit()
            return self.chunk_count(scope)

        texts = [chunk.text for document in changed for chunk in document.chunks]
        vectors = active.embed(texts) if texts else []
        if texts and len(vectors) != len(texts):
            raise ValueError("embedder returned a different number of vectors")
        dim = len(vectors[0]) if vectors else int(stored.get("dim", "0") or active.dim)
        if dim <= 0:
            raise ValueError("cannot index a knowledge scope without a vector dimension")
        self._store(changed, scope, active, vectors, dim=dim, rebuild=rebuild)
        return self.chunk_count(scope)

    def _validate(self, documents: Sequence[KbDocument], scope: Scope) -> list[KbDocument]:
        selected = list(documents)
        for document in selected:
            if document.scope != scope:
                raise ClassificationMismatch(
                    f"document {document.doc_id!r} is {document.scope!r}, not {scope!r}"
                )
        return selected

    def _changes(
        self,
        selected: list[KbDocument],
        scope: Scope,
        active: EmbeddingPort,
        stored: dict[str, str],
    ) -> tuple[list[KbDocument], bool]:
        current_key = _embedder_key(active)
        if stored and stored.get("embedder_key") != current_key:
            return self._rebuild(scope, selected)
        if stored and active.dim > 0 and int(stored.get("dim", "0")) != active.dim:
            return self._rebuild(scope, selected)
        if not stored and self.chunk_count(scope) > 0:
            return self._rebuild(scope, selected)
        existing = self._document_shas(scope)
        changed = [
            document for document in selected if existing.get(document.doc_id) != document.sha256
        ]
        if not changed and not self._vectors_complete(scope):
            return self._rebuild(scope, selected)
        return changed, False

    def _rebuild(self, scope: Scope, selected: list[KbDocument]) -> tuple[list[KbDocument], bool]:
        self._clear_scope(scope)
        return selected, True

    def _store(  # noqa: PLR0913 - internal writer keeps the inputs explicit
        self,
        changed: list[KbDocument],
        scope: Scope,
        active: EmbeddingPort,
        vectors: list[list[float]],
        *,
        dim: int,
        rebuild: bool,
    ) -> None:
        vector_index = build_vector_index(
            self._connection, scope=scope, backend=self._backend, dim=dim
        )
        if not rebuild:
            self._delete_documents(vector_index, [document.doc_id for document in changed])
        with contextlib.suppress(sqlite3.OperationalError):
            self._connection.execute(_WRITE_LOCK)
        vector_iter = iter(vectors)
        for document in changed:
            self._insert_document(document, scope)
            for chunk in document.chunks:
                cursor = self._connection.execute(
                    "INSERT INTO kb_chunks(doc_id, ord, heading, text, scope) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (document.doc_id, chunk.ord, chunk.heading, chunk.text, scope),
                )
                chunk_row_id = int(cursor.lastrowid or 0)
                self._connection.execute(
                    "INSERT INTO kb_fts(rowid, text, heading, scope) VALUES (?, ?, ?, ?)",
                    (chunk_row_id, chunk.text, chunk.heading, scope),
                )
                vector_index.upsert(chunk_row_id, next(vector_iter))
        self._write_meta(scope, active, dim=dim, commit=False)
        self._connection.commit()

    def index_all(
        self, documents: Sequence[KbDocument], *, embedder: EmbeddingPort | None = None
    ) -> int:
        """Index every scope present in ``documents`` and return the total count."""
        total = 0
        for scope in SCOPES:
            selected = [document for document in documents if document.scope == scope]
            if selected:
                total += self.index(selected, scope=scope, embedder=embedder)
        return total

    def chunk_count(self, scope: Scope) -> int:
        row = self._connection.execute(
            "SELECT COUNT(*) FROM kb_chunks WHERE scope = ?", (scope,)
        ).fetchone()
        return int(row[0]) if row else 0

    def document_count(self, scope: Scope) -> int:
        row = self._connection.execute(
            "SELECT COUNT(*) FROM kb_documents WHERE scope = ?", (scope,)
        ).fetchone()
        return int(row[0]) if row else 0

    def meta(self, scope: Scope) -> dict[str, str]:
        rows = self._connection.execute(
            "SELECT key, value FROM kb_meta WHERE key LIKE ?", (f"%:{scope}",)
        ).fetchall()
        result: dict[str, str] = {}
        for key, value in rows:
            name = str(key).rsplit(":", 1)[0]
            result[name] = str(value)
        return result

    def _document_shas(self, scope: Scope) -> dict[str, str]:
        rows = self._connection.execute(
            "SELECT id, sha256 FROM kb_documents WHERE scope = ?", (scope,)
        ).fetchall()
        return {str(row[0]): str(row[1]) for row in rows}

    def _vectors_complete(self, scope: Scope) -> bool:
        stored = self.meta(scope)
        dim = int(stored.get("dim", "0") or 0)
        if dim <= 0:
            return False
        try:
            index = build_vector_index(
                self._connection,
                scope=scope,
                backend=self._backend,
                dim=0 if self._backend == "brute-force" else dim,
            )
            return index.count() == self.chunk_count(scope)
        except sqlite3.Error:
            return False

    def _clear_scope(self, scope: Scope) -> None:
        with contextlib.suppress(sqlite3.Error):
            self._raw_vector_index(scope).reset()
        rows = self._connection.execute(
            "SELECT id FROM kb_chunks WHERE scope = ?", (scope,)
        ).fetchall()
        chunk_ids = [int(row[0]) for row in rows]
        if chunk_ids:
            placeholders = ",".join("?" for _ in chunk_ids)
            self._connection.execute(
                f"DELETE FROM kb_fts WHERE rowid IN ({placeholders})", tuple(chunk_ids)
            )
        self._connection.execute("DELETE FROM kb_chunks WHERE scope = ?", (scope,))
        self._connection.execute("DELETE FROM kb_documents WHERE scope = ?", (scope,))

    def _raw_vector_index(self, scope: Scope) -> VectorIndexPort:
        if self._backend == "sqlite-vec":
            return SqliteVecIndex(self._connection, scope)
        return BruteForceVectorIndex(self._connection, scope)

    def _delete_documents(self, vector_index: VectorIndexPort, doc_ids: Sequence[str]) -> None:
        if not doc_ids:
            return
        placeholders = ",".join("?" for _ in doc_ids)
        rows = self._connection.execute(
            f"SELECT id FROM kb_chunks WHERE doc_id IN ({placeholders})", tuple(doc_ids)
        ).fetchall()
        chunk_ids = [int(row[0]) for row in rows]
        if chunk_ids:
            vector_index.delete(chunk_ids)
            chunk_placeholders = ",".join("?" for _ in chunk_ids)
            self._connection.execute(
                f"DELETE FROM kb_fts WHERE rowid IN ({chunk_placeholders})", tuple(chunk_ids)
            )
        self._connection.execute(
            f"DELETE FROM kb_documents WHERE id IN ({placeholders})", tuple(doc_ids)
        )
        if chunk_ids:
            self._connection.execute(
                f"DELETE FROM kb_chunks WHERE doc_id IN ({placeholders})", tuple(doc_ids)
            )

    def _insert_document(self, document: KbDocument, scope: Scope) -> None:
        self._connection.execute(
            "INSERT OR REPLACE INTO kb_documents"
            "(id, title, version, updated, classification, scope, sha256) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                document.doc_id,
                document.title,
                document.version,
                document.updated.isoformat(),
                document.classification,
                scope,
                document.sha256,
            ),
        )

    def _write_meta(
        self,
        scope: Scope,
        embedder: EmbeddingPort,
        *,
        dim: int,
        commit: bool = True,
    ) -> None:
        timestamp = datetime.now(UTC).isoformat()
        values = {
            "embedder": embedder.id,
            "embedder_key": _embedder_key(embedder),
            "dim": str(dim),
            "backend": self._backend,
            "updated_at": timestamp,
        }
        for key, value in values.items():
            self._connection.execute(
                "INSERT INTO kb_meta(key, value, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
                "updated_at = excluded.updated_at",
                (f"{key}:{scope}", value, timestamp),
            )
        if commit:
            self._connection.commit()


def _embedding_text(chunk: Chunk) -> str:
    return chunk.text


def _embedder_key(embedder: EmbeddingPort) -> str:
    """Provider/model identity, ignoring the dimension suffix.

    Ollama only knows its dimension after the first call, so the key must be
    stable across ``provider:model:0`` and ``provider:model:1024``.
    """
    raw = embedder.id
    return raw.rsplit(":", 1)[0] if ":" in raw else raw


__all__ = ["SCOPES", "RagIndexer"]
