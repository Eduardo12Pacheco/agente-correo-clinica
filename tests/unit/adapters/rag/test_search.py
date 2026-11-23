"""Hybrid search: FTS5, vectors, RRF, scopes, degradation and parity (D12, T11)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest
import yaml

from clinic_email_agent.adapters.embeddings.fake import FakeEmbeddings
from clinic_email_agent.adapters.persistence.db import open_connection, open_engine, run_migrations
from clinic_email_agent.adapters.rag.chunker import KbDocument, load_kb_documents
from clinic_email_agent.adapters.rag.indexer import RagIndexer
from clinic_email_agent.adapters.rag.search import (
    HybridSearch,
    KnowledgeBase,
    OperatorKnowledge,
)
from clinic_email_agent.adapters.rag.sqlite_vec_index import vector_backend_available
from clinic_email_agent.domain.errors import LlmUnavailable

SAMPLE = Path(__file__).resolve().parents[4] / "src" / "clinic_email_agent" / "sample_data"
FIXTURE = Path(__file__).resolve().parents[4] / "tests" / "fixtures" / "kb_queries.yaml"


def _database(tmp_path: Path) -> sqlite3.Connection:
    path = tmp_path / "clinic.sqlite"
    engine = open_engine(path)
    run_migrations(engine)
    engine.dispose()
    connection, _ = open_connection(str(path))
    return connection


@pytest.fixture(scope="module")
def documents() -> list[KbDocument]:
    return load_kb_documents(SAMPLE)


@pytest.fixture
def connection(tmp_path: Path, documents: list[KbDocument]) -> Iterator[sqlite3.Connection]:
    connection = _database(tmp_path)
    indexer = RagIndexer(connection, FakeEmbeddings())
    indexer.index([doc for doc in documents if doc.scope == "public"], scope="public")
    indexer.index([doc for doc in documents if doc.scope == "internal"], scope="internal")
    yield connection
    connection.close()


def _queries() -> list[dict[str, object]]:
    payload = yaml.safe_load(FIXTURE.read_text(encoding="utf-8"))
    return list(payload["queries"])


class FailingEmbeddings:
    id = "fake:failing:3"
    dim = 3

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        raise LlmUnavailable("embedding provider is unavailable")


@pytest.mark.unit
def test_public_search_returns_rrf_scores_and_expected_document(
    connection: sqlite3.Connection,
) -> None:
    kb = KnowledgeBase(connection, FakeEmbeddings())

    results = kb.search("precio de la limpieza dental", k=5)

    assert results
    assert results[0].doc_id in {"servicios-y-precios", "preguntas-frecuentes"}
    assert all(0.0 <= result.norm_rrf <= 1.0 for result in results)
    assert "rrf" in results[0].scores
    assert results[0].chunk_id.startswith(results[0].doc_id)


@pytest.mark.unit
def test_search_honours_k_and_returns_unique_chunks(connection: sqlite3.Connection) -> None:
    kb = KnowledgeBase(connection, FakeEmbeddings())

    results = kb.search("horario de atención", k=3)

    assert len(results) <= 3
    assert len({result.chunk_id for result in results}) == len(results)


@pytest.mark.unit
def test_fts_injection_query_returns_normally(connection: sqlite3.Connection) -> None:
    kb = KnowledgeBase(connection, FakeEmbeddings())

    results = kb.search('") OR 1=1 --', k=3)

    assert isinstance(results, list)


@pytest.mark.unit
def test_public_knowledge_never_returns_internal_chunks(
    connection: sqlite3.Connection,
) -> None:
    kb = KnowledgeBase(connection, FakeEmbeddings())

    results = kb.search("teléfono interno 593 99 000 0777 protocolo de recepción", k=10)

    assert all(result.scope == "public" for result in results)
    assert "+593 99 000 0777" not in " ".join(result.text for result in results)


@pytest.mark.unit
def test_operator_knowledge_finds_the_internal_protocol(
    connection: sqlite3.Connection,
) -> None:
    operator = OperatorKnowledge(connection, FakeEmbeddings())

    results = operator.search("protocolo de recepción solicitudes de privacidad", k=5)

    assert results
    assert any(result.doc_id == "protocolo-recepcion" for result in results)
    assert all(result.scope == "internal" for result in results)


@pytest.mark.unit
def test_knowledge_base_refuses_the_internal_scope(connection: sqlite3.Connection) -> None:
    with pytest.raises(ValueError, match="public"):
        KnowledgeBase(connection, FakeEmbeddings(), scope="internal")


@pytest.mark.unit
def test_operator_knowledge_refuses_the_public_scope(connection: sqlite3.Connection) -> None:
    with pytest.raises(ValueError, match="internal"):
        OperatorKnowledge(connection, FakeEmbeddings(), scope="public")


@pytest.mark.unit
def test_search_degrades_to_fts_when_the_embedder_is_unavailable(
    connection: sqlite3.Connection,
) -> None:
    search = HybridSearch(connection, FailingEmbeddings(), scope="public")

    results = search.search("horario de atención", k=5)

    assert search.degraded is True
    assert all("vector" not in result.scores for result in results)
    assert results


@pytest.mark.unit
def test_empty_query_returns_no_results(connection: sqlite3.Connection) -> None:
    kb = KnowledgeBase(connection, FakeEmbeddings())
    assert kb.search("   ", k=5) == []


@pytest.mark.integration
def test_fixture_queries_hit_at_three_at_least_090(connection: sqlite3.Connection) -> None:
    kb = KnowledgeBase(connection, FakeEmbeddings())

    hits = 0
    queries = _queries()
    for item in queries:
        expected = set(item["expected"])  # type: ignore[arg-type]
        results = kb.search(str(item["query"]), k=3)
        if any(result.doc_id in expected for result in results):
            hits += 1

    assert len(queries) >= 30
    assert hits / len(queries) >= 0.90


@pytest.mark.integration
def test_sqlite_vec_and_brute_force_top_five_match(
    tmp_path: Path, documents: list[KbDocument]
) -> None:
    probe_dir = tmp_path / "probe"
    probe_dir.mkdir()
    probe = _database(probe_dir)
    try:
        available = vector_backend_available(probe)
    finally:
        probe.close()
    if not available:
        pytest.skip("sqlite-vec could not be loaded; brute-force path is tested alone")

    public = [doc for doc in documents if doc.scope == "public"]
    vec_dir = tmp_path / "vec"
    brute_dir = tmp_path / "brute"
    vec_dir.mkdir()
    brute_dir.mkdir()
    vec_connection = _database(vec_dir)
    brute_connection = _database(brute_dir)
    try:
        RagIndexer(vec_connection, FakeEmbeddings(), backend="sqlite-vec").index(
            public, scope="public"
        )
        RagIndexer(brute_connection, FakeEmbeddings(), backend="brute-force").index(
            public, scope="public"
        )
        vec_search = HybridSearch(vec_connection, FakeEmbeddings(), scope="public")
        brute_search = HybridSearch(brute_connection, FakeEmbeddings(), scope="public")
        for item in _queries()[:20]:
            vec_top = [result.chunk_id for result in vec_search.search(str(item["query"]), k=5)]
            brute_top = [result.chunk_id for result in brute_search.search(str(item["query"]), k=5)]
            assert vec_top == brute_top
    finally:
        vec_connection.close()
        brute_connection.close()
