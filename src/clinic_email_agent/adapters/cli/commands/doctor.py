"""``clinic-mail doctor``: local environment and configuration checks (S49/T10)."""

from __future__ import annotations

import contextlib
import json
import socket
import sqlite3
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx
import typer
from rich.console import Console
from rich.table import Table

from clinic_email_agent import __version__
from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.persistence.db import (
    is_up_to_date,
    open_connection,
    open_engine,
)
from clinic_email_agent.adapters.secrets.env_keyring import keyring_available

_STATUS_OK = "ok"
_STATUS_WARN = "warn"
_STATUS_FAIL = "fail"
_STATUS_SKIP = "skip"
_EXPECTED_PYTHON = (3, 12)
_OLLAMA_TIMEOUT_S = 3.0


@dataclass(frozen=True)
class Check:
    """One doctor check result."""

    name: str
    status: str
    detail: str


def _python_check() -> Check:
    version = sys.version.split()[0]
    if sys.version_info < _EXPECTED_PYTHON:
        return Check("python", _STATUS_FAIL, f"Python {version} < 3.12")
    return Check("python", _STATUS_OK, f"Python {version}")


def _sqlite_check() -> Check:
    return Check("sqlite", _STATUS_OK, sqlite3.sqlite_version)


def _fts5_check() -> Check:
    try:
        connection = sqlite3.connect(":memory:")
        try:
            connection.execute("CREATE VIRTUAL TABLE doctor_fts USING fts5(text)")
        finally:
            connection.close()
    except sqlite3.OperationalError as error:
        return Check("fts5", _STATUS_FAIL, f"FTS5 unavailable: {error}")
    return Check("fts5", _STATUS_OK, "FTS5 available")


def _loadable_extensions_check() -> Check:
    connection = sqlite3.connect(":memory:")
    try:
        if not hasattr(connection, "enable_load_extension"):
            return Check(
                "loadable_extensions",
                _STATUS_WARN,
                "Python was built without loadable extensions; brute-force vectors will be used",
            )
        try:
            connection.enable_load_extension(True)
        except (AttributeError, sqlite3.OperationalError) as error:
            return Check("loadable_extensions", _STATUS_WARN, f"extensions disabled: {error}")
        finally:
            with contextlib.suppress(Exception):
                connection.enable_load_extension(False)
    finally:
        connection.close()
    return Check("loadable_extensions", _STATUS_OK, "loadable extensions enabled")


def _vector_index_check() -> Check:
    with tempfile.TemporaryDirectory() as directory:
        path = str(Path(directory) / "doctor.sqlite")
        connection, vec_ok = open_connection(path)
        connection.close()
    if vec_ok:
        return Check("vector_index", _STATUS_OK, "sqlite-vec")
    return Check("vector_index", _STATUS_WARN, "brute-force (sqlite-vec could not be loaded)")


def _data_dir_check(settings: AgentSettings) -> Check:
    try:
        settings.ensure_directories()
        probe = settings.data_dir / ".doctor-write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as error:
        return Check("data_dir", _STATUS_FAIL, f"not writable: {error}")
    return Check("data_dir", _STATUS_OK, "writable")


def _migrations_check(settings: AgentSettings) -> Check:
    if not settings.db_path.exists():
        return Check("migrations", _STATUS_SKIP, "not initialised")
    engine = open_engine(settings.db_path)
    try:
        up_to_date = is_up_to_date(engine)
    except Exception as error:
        return Check("migrations", _STATUS_FAIL, f"cannot read migrations: {error}")
    finally:
        engine.dispose()
    if up_to_date:
        return Check("migrations", _STATUS_OK, "database at head")
    return Check("migrations", _STATUS_FAIL, "database migrations are not at head")


def _kb_index_check(settings: AgentSettings) -> Check:
    if not settings.db_path.exists():
        return Check("kb_index", _STATUS_SKIP, "not initialised")
    try:
        connection = sqlite3.connect(f"file:{settings.db_path}?mode=ro", uri=True)
        try:
            row = connection.execute("SELECT COUNT(*) FROM kb_chunks").fetchone()
        finally:
            connection.close()
    except sqlite3.Error as error:
        return Check("kb_index", _STATUS_WARN, f"not indexed ({error})")
    chunks = int(row[0]) if row else 0
    if chunks == 0:
        return Check("kb_index", _STATUS_WARN, "not indexed (0 chunks)")
    return Check("kb_index", _STATUS_OK, f"{chunks} chunks")


def _sla_check(settings: AgentSettings) -> Check:
    if not settings.db_path.exists():
        return Check("sla", _STATUS_SKIP, "not initialised")
    try:
        connection = sqlite3.connect(f"file:{settings.db_path}?mode=ro", uri=True)
        try:
            rows = connection.execute(
                "SELECT sla_state, COUNT(*) FROM tickets WHERE status = 'open' GROUP BY sla_state"
            ).fetchall()
        finally:
            connection.close()
    except sqlite3.Error as error:
        return Check("sla", _STATUS_WARN, f"cannot read tickets ({error})")
    counts = {str(state): int(count) for state, count in rows}
    total = sum(counts.values())
    breached = counts.get("breached", 0)
    at_risk = counts.get("at_risk", 0)
    if breached:
        return Check("sla", _STATUS_WARN, f"{breached} breached of {total} open tickets")
    return Check("sla", _STATUS_OK, f"{total} open tickets ({at_risk} at risk, 0 breached)")


def _mailbox_check(settings: AgentSettings) -> Check:
    if not settings.db_path.exists():
        return Check("mailbox", _STATUS_SKIP, "not initialised")
    try:
        connection = sqlite3.connect(f"file:{settings.db_path}?mode=ro", uri=True)
        try:
            row = connection.execute(
                "SELECT COUNT(*) FROM mail_accounts WHERE enabled = 1"
            ).fetchone()
        finally:
            connection.close()
    except sqlite3.Error:
        return Check("mailbox", _STATUS_WARN, "no persisted accounts; simulator available")
    enabled = int(row[0]) if row else 0
    if enabled == 0:
        return Check("mailbox", _STATUS_OK, "simulator ready (no persisted accounts)")
    return Check("mailbox", _STATUS_OK, f"{enabled} enabled account(s)")


def _port_check(settings: AgentSettings) -> Check:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((settings.api_host, settings.api_port))
        except OSError as error:
            return Check(
                "port", _STATUS_WARN, f"{settings.api_host}:{settings.api_port} busy ({error})"
            )
    return Check("port", _STATUS_OK, f"{settings.api_host}:{settings.api_port} free")


def _ollama_check(settings: AgentSettings, offline: bool) -> Check:
    if offline:
        return Check("ollama", _STATUS_SKIP, "offline")
    try:
        response = httpx.get(
            f"{settings.ollama_url.rstrip('/')}/api/tags", timeout=_OLLAMA_TIMEOUT_S
        )
        response.raise_for_status()
        payload = response.json()
    except Exception as error:
        return Check("ollama", _STATUS_WARN, f"not reachable: {error}")
    names = {
        str(entry.get("name", "")) for entry in payload.get("models", []) if isinstance(entry, dict)
    }

    def present(model: str) -> bool:
        return model in names or f"{model}:latest" in names

    missing = [model for model in (settings.llm_model, settings.embed_model) if not present(model)]
    if missing:
        return Check("ollama", _STATUS_WARN, f"models not pulled: {', '.join(missing)}")
    return Check("ollama", _STATUS_OK, f"models present at {settings.ollama_url}")


def _keyring_check() -> Check:
    if keyring_available():
        return Check("keyring", _STATUS_OK, "available")
    return Check("keyring", _STATUS_WARN, "not available; use environment variables")


def _real_accounts_check(settings: AgentSettings) -> Check:
    if not settings.mail_real_enabled:
        return Check("real_accounts", _STATUS_OK, "disabled (simulator only)")
    has_password = bool(settings.mail_imap_password or settings.mail_smtp_password)
    has_oauth = bool(settings.mail_oauth_token_command)
    if has_password or has_oauth:
        return Check("real_accounts", _STATUS_OK, "enabled with credentials configured")
    return Check(
        "real_accounts",
        _STATUS_WARN,
        "enabled but no IMAP/SMTP password or OAuth token command is configured",
    )


def run_checks(settings: AgentSettings, *, offline: bool = False) -> list[Check]:
    """Run every doctor check without mutating business data."""
    return [
        _python_check(),
        _sqlite_check(),
        _fts5_check(),
        _loadable_extensions_check(),
        _vector_index_check(),
        _data_dir_check(settings),
        _migrations_check(settings),
        _kb_index_check(settings),
        _sla_check(settings),
        _mailbox_check(settings),
        _port_check(settings),
        _ollama_check(settings, offline),
        _keyring_check(),
        _real_accounts_check(settings),
    ]


def doctor_command(
    offline: bool = typer.Option(False, "--offline", help="Skip Ollama and network checks."),
    json_output: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Check Python, SQLite, data directory, ports, Ollama, keyring and flags."""
    checks = run_checks(AgentSettings(), offline=offline)
    failed = any(check.status == _STATUS_FAIL for check in checks)
    if json_output:
        payload = {
            "version": __version__,
            "ok": not failed,
            "checks": [asdict(check) for check in checks],
        }
        typer.echo(json.dumps(payload, ensure_ascii=False))
    else:
        table = Table(title=f"clinic-mail doctor {__version__}", show_lines=False)
        table.add_column("Check", style="bold")
        table.add_column("Status")
        table.add_column("Detail")
        colors = {
            _STATUS_OK: "green",
            _STATUS_WARN: "yellow",
            _STATUS_FAIL: "red",
            _STATUS_SKIP: "cyan",
        }
        for check in checks:
            table.add_row(check.name, f"[{colors[check.status]}]{check.status}[/]", check.detail)
        Console().print(table)
    if failed:
        raise typer.Exit(code=3)


__all__ = ["Check", "doctor_command", "run_checks"]
