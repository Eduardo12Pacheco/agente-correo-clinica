"""End-to-end RAG acceptance over the bundled knowledge base (S44, T11)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from clinic_email_agent.adapters.cli.main import app
from clinic_email_agent.adapters.embeddings.fake import FakeEmbeddings
from clinic_email_agent.adapters.persistence.db import open_connection, open_engine, run_migrations
from clinic_email_agent.adapters.rag.chunker import load_kb_documents
from clinic_email_agent.adapters.rag.indexer import RagIndexer
from clinic_email_agent.adapters.rag.search import KnowledgeBase, OperatorKnowledge

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "src" / "clinic_email_agent" / "sample_data"
FIXTURE = ROOT / "tests" / "fixtures" / "kb_queries.yaml"

INTERNAL_QUERIES = [
    "+593 99 000 0777",
    "protocolo de recepción",
    "Teléfono de escalamiento interno",
    "Solicitudes de privacidad LOPDP registrar un ticket de tipo privacy",
    "Quejas crear un ticket de tipo complaint con prioridad high",
    "Emergencias llamar al odontólogo de turno y al número interno",
    "Correos sospechosos no abrir enlaces ni adjuntos",
    "Mover el mensaje a Cuarentena y avisar al administrador",
    "Toda acción sobre tickets queda en la auditoría de la consola",
    "Nunca reenviar credenciales, tokens ni datos de pacientes",
    "supervisión de recepción coordinación",
    "escalar al responsable de privacidad por el teléfono interno",
    "objetivo de atención quince días hábiles",
    "registrar los hechos sin transcribir datos clínicos",
    "responder con un plazo concreto y dar seguimiento hasta el cierre",
    "si el correo describe sangrado abundante crear ticket emergency urgent",
    "no prometer horarios ni diagnósticos solo coordinar la atención",
    "documento interno no debe compartirse con pacientes",
    "no editar ni borrar registros de auditoría",
    "no incluir datos clínicos en la respuesta por correo",
    "confirmar la identidad del solicitante y del representante legal",
    "número interno de recepción",
    "procedimiento interno para quejas",
    "procedimiento interno para emergencias",
    "enviar el acuse de emergencia con la línea pública",
    "contacto interno del responsable de privacidad",
    "sala de espera y supervisor de recepción",
    "circulares internas de la clínica",
    "teléfono que no debe darse a los pacientes",
    "personal de recepción y sus procedimientos",
]


def _database(tmp_path: Path) -> sqlite3.Connection:
    path = tmp_path / "clinic.sqlite"
    engine = open_engine(path)
    run_migrations(engine)
    engine.dispose()
    connection, _ = open_connection(str(path))
    return connection


def _queries() -> list[dict[str, object]]:
    payload = yaml.safe_load(FIXTURE.read_text(encoding="utf-8"))
    return list(payload["queries"])


@pytest.fixture
def connection(tmp_path: Path) -> sqlite3.Connection:
    connection = _database(tmp_path)
    documents = load_kb_documents(SAMPLE)
    indexer = RagIndexer(connection, FakeEmbeddings())
    indexer.index([doc for doc in documents if doc.scope == "public"], scope="public")
    indexer.index([doc for doc in documents if doc.scope == "internal"], scope="internal")
    yield connection
    connection.close()


@pytest.mark.integration
def test_fake_embeddings_hit_at_three_is_recorded(connection: sqlite3.Connection) -> None:
    kb = KnowledgeBase(connection, FakeEmbeddings())
    hits = 0
    for item in _queries():
        expected = set(item["expected"])  # type: ignore[arg-type]
        if any(result.doc_id in expected for result in kb.search(str(item["query"]), k=3)):
            hits += 1
    assert hits / len(_queries()) >= 0.90


@pytest.mark.integration
def test_patient_queries_never_retrieve_the_internal_protocol(
    connection: sqlite3.Connection,
) -> None:
    kb = KnowledgeBase(connection, FakeEmbeddings())

    for query in INTERNAL_QUERIES:
        results = kb.search(query, k=5)
        assert all(result.scope == "public" for result in results), query
        assert all(result.doc_id != "protocolo-recepcion" for result in results), query


@pytest.mark.integration
def test_operator_knowledge_retrieves_the_internal_protocol(
    connection: sqlite3.Connection,
) -> None:
    operator = OperatorKnowledge(connection, FakeEmbeddings())

    for query in INTERNAL_QUERIES[:10]:
        results = operator.search(query, k=5)
        assert all(result.scope == "internal" for result in results), query
    assert any(
        result.doc_id == "protocolo-recepcion"
        for query in INTERNAL_QUERIES[:5]
        for result in operator.search(query, k=5)
    )


@pytest.mark.integration
def test_cli_seed_kb_index_search_and_stats() -> None:
    runner = CliRunner()

    seeded = runner.invoke(app, ["seed"])
    assert seeded.exit_code == 0, seeded.output

    indexed = runner.invoke(app, ["kb", "index", "--embed", "fake"])
    assert indexed.exit_code == 0, indexed.output
    assert "chunks" in indexed.output

    search = runner.invoke(app, ["kb", "search", "precio de limpieza dental", "--k", "3"])
    assert search.exit_code == 0, search.output
    assert "servicios-y-precios" in search.output
    assert "preguntas-frecuentes" in search.output

    stats = runner.invoke(app, ["kb", "stats"])
    assert stats.exit_code == 0, stats.output
    assert "fake:hash:256" in stats.output
    assert "sqlite-vec" in stats.output or "brute-force" in stats.output


@pytest.mark.integration
def test_cli_kb_index_can_target_the_internal_scope() -> None:
    runner = CliRunner()

    assert runner.invoke(app, ["seed"]).exit_code == 0
    result = runner.invoke(app, ["kb", "index", "--embed", "fake", "--scope", "internal"])

    assert result.exit_code == 0, result.output
    assert "internal" in result.output
