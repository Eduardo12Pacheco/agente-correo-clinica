"""Indexer: incremental SHA-256 indexing, scopes and vector backends (D12, T11)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest

from clinic_email_agent.adapters.embeddings.fake import FakeEmbeddings
from clinic_email_agent.adapters.persistence.db import open_connection, open_engine, run_migrations
from clinic_email_agent.adapters.rag.bruteforce_index import TABLE as BRUTE_FORCE_TABLE
from clinic_email_agent.adapters.rag.chunker import KbDocument, chunk_markdown, load_kb_documents
from clinic_email_agent.adapters.rag.indexer import RagIndexer
from clinic_email_agent.adapters.rag.sqlite_vec_index import vector_backend_available
from clinic_email_agent.application.ports.embeddings import EmbeddingPort
from clinic_email_agent.domain.errors import ClassificationMismatch

SAMPLE = Path(__file__).resolve().parents[4] / "src" / "clinic_email_agent" / "sample_data"


class SpyEmbeddings:
    """Count embedded texts and delegate to the deterministic fake embedder."""

    def __init__(self, inner: EmbeddingPort) -> None:
        self.inner = inner
        self.texts: list[str] = []

    @property
    def id(self) -> str:
        return self.inner.id

    @property
    def dim(self) -> int:
        return self.inner.dim

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.texts.extend(texts)
        return self.inner.embed(texts)


@pytest.fixture
def connection(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    database = tmp_path / "clinic.sqlite"
    engine = open_engine(database)
    run_migrations(engine)
    engine.dispose()
    connection, _ = open_connection(str(database))
    yield connection
    connection.close()


@pytest.fixture(scope="module")
def documents() -> list[KbDocument]:
    return load_kb_documents(SAMPLE)


def _public(documents: list[KbDocument]) -> list[KbDocument]:
    return [doc for doc in documents if doc.scope == "public"]


def _internal(documents: list[KbDocument]) -> list[KbDocument]:
    return [doc for doc in documents if doc.scope == "internal"]


def _count(connection: sqlite3.Connection, table: str, where: str = "") -> int:
    row = connection.execute(f"SELECT COUNT(*) FROM {table} {where}").fetchone()
    return int(row[0]) if row else 0


@pytest.mark.unit
def test_indexes_public_documents_and_reports_the_chunk_count(
    connection: sqlite3.Connection, documents: list[KbDocument]
) -> None:
    indexer = RagIndexer(connection, FakeEmbeddings())

    indexed = indexer.index(_public(documents), scope="public")

    assert indexed == _count(connection, "kb_chunks", "WHERE scope = 'public'")
    assert indexed == sum(len(doc.chunks) for doc in _public(documents))
    assert _count(connection, "kb_documents") == 18
    assert _count(connection, "kb_fts") == indexed
    assert indexer.chunk_count("public") == indexed
    assert indexer.document_count("public") == 18
    assert indexer.meta("public")["embedder"] == "fake:hash:256"
    assert indexer.meta("public")["dim"] == "256"
    # sqlite-vec cannot load on some runners (e.g. the python.org macOS build);
    # the indexer then falls back to brute force, which is the intended behaviour.
    expected_backend = "sqlite-vec" if vector_backend_available(connection) else "brute-force"
    assert indexer.meta("public")["backend"] == expected_backend


@pytest.mark.unit
def test_second_index_of_unchanged_documents_does_not_reembed(
    connection: sqlite3.Connection, documents: list[KbDocument]
) -> None:
    public = _public(documents)
    spy = SpyEmbeddings(FakeEmbeddings())
    indexer = RagIndexer(connection, spy)

    first = indexer.index(public, scope="public")
    embedded_after_first = len(spy.texts)
    second = indexer.index(public, scope="public")

    assert first == second
    assert len(spy.texts) == embedded_after_first


@pytest.mark.unit
def test_changed_document_is_reembedded_alone(
    connection: sqlite3.Connection, documents: list[KbDocument]
) -> None:
    public = _public(documents)
    spy = SpyEmbeddings(FakeEmbeddings())
    indexer = RagIndexer(connection, spy)
    indexer.index(public, scope="public")
    embedded_after_first = len(spy.texts)

    changed = chunk_markdown(
        target_source_with_change(),
        doc_id="horarios-y-sedes",
        classification="public",
    )
    updated = [changed if doc.doc_id == changed.doc_id else doc for doc in public]

    indexer.index(updated, scope="public")

    assert len(spy.texts) == embedded_after_first + len(changed.chunks)
    assert indexer.document_count("public") == 18
    assert _count(connection, "kb_fts") == indexer.chunk_count("public")


@pytest.mark.unit
def test_changing_the_embedder_id_rebuilds_the_scope(
    connection: sqlite3.Connection, documents: list[KbDocument]
) -> None:
    public = _public(documents)
    RagIndexer(connection, FakeEmbeddings(dim=256)).index(public, scope="public")

    other = SpyEmbeddings(FakeEmbeddings(dim=128))
    indexer = RagIndexer(connection, other)
    indexed = indexer.index(public, scope="public")

    assert indexed == sum(len(doc.chunks) for doc in public)
    assert len(other.texts) == indexed
    assert indexer.meta("public")["dim"] == "128"
    assert indexer.meta("public")["embedder"] == "fake:hash:128"


@pytest.mark.unit
def test_wrong_classification_for_the_scope_raises(
    connection: sqlite3.Connection, documents: list[KbDocument]
) -> None:
    indexer = RagIndexer(connection, FakeEmbeddings())

    with pytest.raises(ClassificationMismatch):
        indexer.index(_internal(documents), scope="public")


@pytest.mark.unit
def test_internal_scope_is_separate_from_public(
    connection: sqlite3.Connection, documents: list[KbDocument]
) -> None:
    indexer = RagIndexer(connection, FakeEmbeddings())
    indexer.index(_public(documents), scope="public")
    internal = indexer.index(_internal(documents), scope="internal")

    assert internal > 0
    assert indexer.document_count("public") == 18
    assert indexer.document_count("internal") == 1
    row = connection.execute("SELECT COUNT(*) FROM kb_chunks WHERE scope = 'internal'").fetchone()
    assert int(row[0]) == internal


@pytest.mark.unit
def test_brute_force_backend_can_be_forced(
    connection: sqlite3.Connection, documents: list[KbDocument]
) -> None:
    indexer = RagIndexer(connection, FakeEmbeddings(), backend="brute-force")

    indexed = indexer.index(_public(documents), scope="public")

    assert indexer.backend == "brute-force"
    assert indexer.meta("public")["backend"] == "brute-force"
    assert indexed == _count(connection, "kb_vectors", "WHERE scope = 'public'")


def target_source_with_change() -> str:
    """Return a valid alternate document with the same id and different bytes."""
    return """---
id: horarios-y-sedes
title: Horarios y sedes
version: 2
updated: 2026-11-22
classification: public
---

# Horarios y sedes

## Horario de atención

- Lunes a viernes: 08:00 a 19:00.
- Sábados: 08:00 a 13:00.
- Domingos y feriados nacionales: cerrado.
- Actualización de prueba: atención extendida en diciembre.
"""


@pytest.mark.unit
def test_unknown_backend_is_rejected(connection: sqlite3.Connection) -> None:
    with pytest.raises(ValueError, match="backend"):
        RagIndexer(connection, FakeEmbeddings(), backend="magic")


@pytest.mark.unit
def test_index_all_indexes_both_scopes(
    connection: sqlite3.Connection, documents: list[KbDocument]
) -> None:
    indexer = RagIndexer(connection, FakeEmbeddings())

    total = indexer.index_all(documents)

    assert total == indexer.chunk_count("public") + indexer.chunk_count("internal")
    assert indexer.document_count("public") == 18
    assert indexer.document_count("internal") == 1


@pytest.mark.unit
def test_missing_vectors_force_a_reindex(
    connection: sqlite3.Connection, documents: list[KbDocument]
) -> None:
    public = _public(documents)
    spy = SpyEmbeddings(FakeEmbeddings())
    indexer = RagIndexer(connection, spy)
    indexer.index(public, scope="public")
    embedded_after_first = len(spy.texts)
    # Drop one stored vector from whichever backend is active (vec0 or brute force).
    table = "kb_vec_public" if indexer.backend == "sqlite-vec" else BRUTE_FORCE_TABLE
    connection.execute(f"DELETE FROM {table} WHERE rowid = (SELECT MIN(rowid) FROM {table})")
    connection.commit()

    indexer.index(public, scope="public")

    assert len(spy.texts) == embedded_after_first * 2
