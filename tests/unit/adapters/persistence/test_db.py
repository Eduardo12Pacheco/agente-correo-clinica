"""Schema, pragma and migration tests for the SQLite persistence adapter (T7)."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import inspect, text

from clinic_email_agent.adapters.persistence.db import (
    current_revision,
    head_revision,
    open_connection,
    open_engine,
    run_migrations,
    session_factory,
)
from clinic_email_agent.adapters.persistence.models import Base


def _engine(tmp_path: Path):
    return open_engine(tmp_path / "clinic.sqlite")


class TestPragmas:
    def test_connection_pragmas_are_applied(self, tmp_path: Path) -> None:
        engine = _engine(tmp_path)
        with engine.connect() as conn:
            assert conn.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
            assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            assert conn.exec_driver_sql("PRAGMA synchronous").scalar() == 1
            assert conn.exec_driver_sql("PRAGMA busy_timeout").scalar() == 5000
        engine.dispose()

    def test_open_connection_returns_sqlite_connection(self, tmp_path: Path) -> None:
        conn, vec_ok = open_connection(str(tmp_path / "raw.sqlite"))
        try:
            assert conn.execute("SELECT 1").fetchone() == (1,)
            assert isinstance(vec_ok, bool)
        finally:
            conn.close()


class TestMigrations:
    def test_fresh_database_migrates_to_head(self, tmp_path: Path) -> None:
        engine = _engine(tmp_path)
        run_migrations(engine)
        assert current_revision(engine) == head_revision()
        tables = set(inspect(engine).get_table_names())
        expected = {
            "patients",
            "clinical_records",
            "appointments",
            "threads",
            "tickets",
            "mail_messages",
            "drafts",
            "draft_revisions",
            "audit_events",
            "traces",
            "trace_spans",
            "users",
            "processed_ids",
            "ticket_seq",
        }
        assert expected <= tables
        engine.dispose()

    def test_metadata_matches_reflected_schema(self, tmp_path: Path) -> None:
        engine = _engine(tmp_path)
        run_migrations(engine)
        inspector = inspect(engine)

        reflected_tables = set(inspector.get_table_names()) - {"alembic_version"}
        assert reflected_tables == set(Base.metadata.tables)

        for table in Base.metadata.sorted_tables:
            reflected_columns = {column["name"] for column in inspector.get_columns(table.name)}
            assert reflected_columns == set(table.columns.keys()), table.name

            reflected_indexes = {
                tuple(sorted(index["column_names"]))
                for index in inspector.get_indexes(table.name)
                if index["name"] is not None
            }
            expected_indexes = {
                tuple(sorted(column.name for column in index.columns)) for index in table.indexes
            }
            assert reflected_indexes == expected_indexes, table.name
        engine.dispose()

    def test_session_factory_yields_working_session(self, tmp_path: Path) -> None:
        engine = _engine(tmp_path)
        run_migrations(engine)
        factory = session_factory(engine)
        with factory() as session:
            assert session.execute(text("SELECT 1")).scalar() == 1
        engine.dispose()
