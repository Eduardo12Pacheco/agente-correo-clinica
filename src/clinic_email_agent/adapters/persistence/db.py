"""SQLite engine, pragmas, migrations and raw connections (D13, D37).

Business data lives in one SQLite file in WAL mode.  Alembic is driven
programmatically from the packaged migration directory, so no ``alembic.ini``
file has to be located at runtime.
"""

from __future__ import annotations

import contextlib
import sqlite3
from collections.abc import Iterator
from importlib import resources
from pathlib import Path

import sqlalchemy
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

_MIGRATIONS_PACKAGE = "clinic_email_agent.adapters.persistence"
_PRAGMAS = (
    "PRAGMA journal_mode=WAL",
    "PRAGMA synchronous=NORMAL",
    "PRAGMA foreign_keys=ON",
    "PRAGMA busy_timeout=5000",
)


def open_engine(path: Path | str, *, want_vec: bool = True) -> Engine:
    """Create a SQLite engine with the clinic pragmas applied per connection.

    ``want_vec`` is accepted so callers can express intent before the RAG
    adapters exist; the vector extension is loaded by ``open_connection``.
    """
    del want_vec
    target = str(path)
    url = "sqlite://" if target == ":memory:" else f"sqlite:///{target}"
    engine = create_engine(url, future=True, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _apply_pragmas(dbapi_connection: sqlite3.Connection, _record: object) -> None:
        cursor = dbapi_connection.cursor()
        try:
            for pragma in _PRAGMAS:
                cursor.execute(pragma)
        finally:
            cursor.close()

    return engine


def session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return the session factory used by the repositories."""
    return sessionmaker(bind=engine, expire_on_commit=False, class_=Session)


def _alembic_config() -> Config:
    script_location = resources.files(_MIGRATIONS_PACKAGE).joinpath("migrations")
    config = Config()
    config.set_main_option("script_location", str(script_location))
    return config


def run_migrations(engine: Engine) -> None:
    """Upgrade the database to the latest packaged revision."""
    config = _alembic_config()
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")


def current_revision(engine: Engine) -> str | None:
    """Return the revision stored in ``alembic_version`` (``None`` if absent)."""
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def head_revision() -> str | None:
    """Return the latest revision known to the packaged migration scripts."""
    return ScriptDirectory.from_config(_alembic_config()).get_current_head()


def is_up_to_date(engine: Engine) -> bool:
    """Return whether the database is migrated to head."""
    return current_revision(engine) == head_revision()


def open_connection(path: str, *, want_vec: bool = True) -> tuple[sqlite3.Connection, bool]:
    """Open a raw sqlite3 connection and try to load ``sqlite-vec`` (D13).

    Returns the connection plus whether the vec extension loaded.  A failure
    is not an error: callers fall back to the brute-force vector index.
    """
    connection = sqlite3.connect(path, check_same_thread=False)
    vec_ok = False
    if want_vec:
        try:
            connection.enable_load_extension(True)
            import sqlite_vec  # noqa: PLC0415 - optional at runtime (D13)

            sqlite_vec.load(connection)
            vec_ok = True
        except (AttributeError, ImportError, sqlite3.OperationalError):
            vec_ok = False
        finally:
            with contextlib.suppress(Exception):
                connection.enable_load_extension(False)
    return connection, vec_ok


def iter_tables(engine: Engine) -> Iterator[str]:
    """Yield user table names (used by the schema drift test)."""
    yield from sqlalchemy.inspect(engine).get_table_names()
