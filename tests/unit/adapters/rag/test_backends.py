"""Vector backend contracts: sqlite-vec and the brute-force fallback (D13)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from clinic_email_agent.adapters.persistence.db import open_connection, open_engine, run_migrations
from clinic_email_agent.adapters.rag.bruteforce_index import BruteForceVectorIndex
from clinic_email_agent.adapters.rag.sqlite_vec_index import (
    SqliteVecIndex,
    build_vector_index,
    normalise,
    table_name,
    vector_backend_available,
)


def _connection(tmp_path: Path, *, want_vec: bool = True) -> sqlite3.Connection:
    path = tmp_path / "clinic.sqlite"
    engine = open_engine(path)
    run_migrations(engine)
    engine.dispose()
    connection, _ = open_connection(str(path), want_vec=want_vec)
    return connection


@pytest.mark.unit
def test_normalise_is_a_no_op_for_the_zero_vector() -> None:
    assert normalise([0.0, 0.0]) == [0.0, 0.0]


@pytest.mark.unit
def test_table_name_rejects_an_unknown_scope() -> None:
    assert table_name("public") == "kb_vec_public"
    with pytest.raises(ValueError, match="scope"):
        table_name("secret")  # type: ignore[arg-type]


@pytest.mark.unit
def test_brute_force_round_trip(tmp_path: Path) -> None:
    connection = _connection(tmp_path)
    try:
        index = BruteForceVectorIndex(connection, "public")
        with pytest.raises(ValueError, match="dimension"):
            index.ensure(0)
        index.ensure(4)
        index.upsert(1, [1.0, 0.0, 0.0, 0.0])
        index.upsert(2, [0.0, 1.0, 0.0, 0.0])
        assert index.count() == 2
        assert index.dim == 4
        assert [chunk_id for chunk_id, _ in index.search([1.0, 0.0, 0.0, 0.0], k=2)] == [1, 2]
        assert index.search([1.0, 0.0, 0.0, 0.0], k=0) == []
        index.delete([1])
        assert index.count() == 1
        index.delete([])
        index.reset()
        assert index.count() == 0
    finally:
        connection.close()


@pytest.mark.unit
def test_brute_force_zero_query_ranks_by_stored_norm(tmp_path: Path) -> None:
    connection = _connection(tmp_path)
    try:
        index = BruteForceVectorIndex(connection, "internal")
        index.ensure(2)
        index.upsert(7, [3.0, 4.0])
        results = index.search([0.0, 0.0], k=5)
        assert results == [(7, 0.0)]
    finally:
        connection.close()


@pytest.mark.unit
def test_sqlite_vec_round_trip_when_available(tmp_path: Path) -> None:
    connection = _connection(tmp_path)
    try:
        if not vector_backend_available(connection):
            pytest.skip("sqlite-vec could not be loaded on this machine")
        index = SqliteVecIndex(connection, "public")
        with pytest.raises(ValueError, match="dimension"):
            index.ensure(0)
        index.ensure(4)
        index.upsert(1, [1.0, 0.0, 0.0, 0.0])
        index.upsert(2, [0.0, 1.0, 0.0, 0.0])
        assert index.count() == 2
        hits = index.search([1.0, 0.0, 0.0, 0.0], k=2)
        assert hits[0][0] == 1
        assert index.search([1.0, 0.0, 0.0, 0.0], k=0) == []
        index.delete([1])
        assert index.count() == 1
        index.ensure(2)
        assert index.dim == 2
        index.reset()
        assert index.count() == 0
    finally:
        connection.close()


@pytest.mark.unit
def test_build_vector_index_rejects_an_unknown_backend(tmp_path: Path) -> None:
    connection = _connection(tmp_path)
    try:
        with pytest.raises(ValueError, match="backend"):
            build_vector_index(connection, scope="public", backend="magic", dim=4)
    finally:
        connection.close()


@pytest.mark.unit
def test_vector_backend_unavailable_without_extension(tmp_path: Path) -> None:
    connection = _connection(tmp_path, want_vec=False)
    try:
        assert vector_backend_available(connection) is False
    finally:
        connection.close()
