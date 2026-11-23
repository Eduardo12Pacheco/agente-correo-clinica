"""Tests for ``clinic-mail doctor`` (S49/T10)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from typer.testing import CliRunner

from clinic_email_agent.adapters.cli.commands import doctor as doctor_module
from clinic_email_agent.adapters.cli.main import app
from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.persistence.db import open_engine, run_migrations

runner = CliRunner()

EXPECTED_CHECKS = {
    "python",
    "sqlite",
    "fts5",
    "loadable_extensions",
    "vector_index",
    "data_dir",
    "migrations",
    "kb_index",
    "sla",
    "mailbox",
    "port",
    "ollama",
    "keyring",
    "real_accounts",
}


def test_offline_checks_cover_every_check_name() -> None:
    checks = doctor_module.run_checks(AgentSettings(), offline=True)
    assert {check.name for check in checks} == EXPECTED_CHECKS
    assert not [check for check in checks if check.status == "fail"]


def test_offline_json_exits_zero_and_reports_all_checks() -> None:
    result = runner.invoke(app, ["doctor", "--offline", "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert {check["name"] for check in payload["checks"]} == EXPECTED_CHECKS
    assert payload["ok"] is True
    ollama = next(check for check in payload["checks"] if check["name"] == "ollama")
    assert ollama["status"] == "skip"


def test_migrations_and_kb_index_are_checked_when_the_db_exists(
    tmp_path: Path, monkeypatch
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("CLINIC_HOME", str(home))
    engine = open_engine(home / "clinic.sqlite")
    run_migrations(engine)
    engine.dispose()
    checks = {
        check.name: check for check in doctor_module.run_checks(AgentSettings(), offline=True)
    }
    assert checks["migrations"].status == "ok"
    assert checks["kb_index"].status == "warn"
    assert "not indexed" in checks["kb_index"].detail


def test_uninitialised_db_is_skipped(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("CLINIC_HOME", str(tmp_path / "fresh"))
    checks = {
        check.name: check for check in doctor_module.run_checks(AgentSettings(), offline=True)
    }
    assert checks["migrations"].status == "skip"
    assert checks["migrations"].detail == "not initialised"
    assert checks["kb_index"].status == "skip"


def test_any_failure_exits_with_code_three(monkeypatch) -> None:
    failing = [
        doctor_module.Check(name="python", status="fail", detail="too old"),
        doctor_module.Check(name="sqlite", status="ok", detail="3.45"),
    ]
    monkeypatch.setattr(doctor_module, "run_checks", lambda *_args, **_kwargs: failing)
    result = runner.invoke(app, ["doctor", "--offline"])
    assert result.exit_code == 3


def test_doctor_renders_a_table_in_human_mode() -> None:
    result = runner.invoke(app, ["doctor", "--offline"])
    assert result.exit_code == 0
    assert "python" in result.output
    assert "vector_index" in result.output


def test_ollama_check_ok_and_missing_models(monkeypatch) -> None:
    class Response:
        def __init__(self, payload: dict[str, object]) -> None:
            self._payload = payload

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return self._payload

    monkeypatch.setattr(
        doctor_module.httpx,
        "get",
        lambda *_args, **_kwargs: Response(
            {
                "models": [
                    {"name": "qwen2.5:7b-instruct"},
                    {"name": "bge-m3:latest"},
                ]
            }
        ),
    )
    check = doctor_module._ollama_check(AgentSettings(), offline=False)
    assert check.status == "ok"

    monkeypatch.setattr(
        doctor_module.httpx, "get", lambda *_args, **_kwargs: Response({"models": []})
    )
    check = doctor_module._ollama_check(AgentSettings(), offline=False)
    assert check.status == "warn"
    assert "not pulled" in check.detail


def test_ollama_check_reports_unreachable(monkeypatch) -> None:
    def boom(*_args, **_kwargs):
        raise OSError("connection refused")

    monkeypatch.setattr(doctor_module.httpx, "get", boom)
    check = doctor_module._ollama_check(AgentSettings(), offline=False)
    assert check.status == "warn"
    assert "not reachable" in check.detail


def test_busy_port_is_a_warning(monkeypatch) -> None:
    def busy_bind(self, address):
        raise OSError("address already in use")

    monkeypatch.setattr("socket.socket.bind", busy_bind)
    check = doctor_module._port_check(AgentSettings())
    assert check.status == "warn"


def test_data_dir_failure_is_a_failure(tmp_path: Path, monkeypatch) -> None:
    blocker = tmp_path / "blocked"
    blocker.write_text("not a directory", encoding="utf-8")
    monkeypatch.setenv("CLINIC_HOME", str(blocker))
    check = doctor_module._data_dir_check(AgentSettings())
    assert check.status == "fail"


def test_migrations_behind_head_fail(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("CLINIC_HOME", str(home))
    sqlite3.connect(home / "clinic.sqlite").close()
    check = doctor_module._migrations_check(AgentSettings())
    assert check.status == "fail"


def test_keyring_and_real_account_warnings(monkeypatch) -> None:
    monkeypatch.setattr(doctor_module, "keyring_available", lambda: False)
    assert doctor_module._keyring_check().status == "warn"

    monkeypatch.setenv("CLINIC_MAIL_REAL_ENABLED", "true")
    assert doctor_module._real_accounts_check(AgentSettings()).status == "warn"
    monkeypatch.setenv("CLINIC_MAIL_OAUTH_TOKEN_COMMAND", "token-command")
    assert doctor_module._real_accounts_check(AgentSettings()).status == "ok"


def test_failing_json_report_sets_ok_false(monkeypatch) -> None:
    failing = [doctor_module.Check(name="python", status="fail", detail="too old")]
    monkeypatch.setattr(doctor_module, "run_checks", lambda *_args, **_kwargs: failing)
    result = runner.invoke(app, ["doctor", "--offline", "--json"])
    assert result.exit_code == 3
    payload = json.loads(result.output)
    assert payload["ok"] is False
