"""LangGraph ``SqliteSaver`` construction (D7, S40)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver


@dataclass(slots=True)
class Checkpointer:
    """A checkpointer together with the connection that owns it."""

    saver: SqliteSaver
    connection: sqlite3.Connection

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self.connection.close()


def open_checkpointer(path: Path | str) -> Checkpointer:
    """Open (and initialise) the checkpointer database with WAL pragmas."""
    connection = sqlite3.connect(str(path), check_same_thread=False)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA busy_timeout=5000")
    saver = SqliteSaver(connection)
    saver.setup()
    return Checkpointer(saver=saver, connection=connection)
