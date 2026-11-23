"""Tests for ``clinic-mail docs config`` (T10/S47)."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from clinic_email_agent.adapters.cli.main import app
from clinic_email_agent.adapters.config import render_config_doc

runner = CliRunner()


def test_docs_config_writes_the_expected_document(tmp_path: Path) -> None:
    out = tmp_path / "CONFIGURATION.md"
    result = runner.invoke(app, ["docs", "config", "--out", str(out)])
    assert result.exit_code == 0
    assert out.read_text(encoding="utf-8") == render_config_doc()


def test_docs_config_check_passes_for_generated_file(tmp_path: Path) -> None:
    out = tmp_path / "CONFIGURATION.md"
    assert runner.invoke(app, ["docs", "config", "--out", str(out)]).exit_code == 0
    result = runner.invoke(app, ["docs", "config", "--check", "--out", str(out)])
    assert result.exit_code == 0


def test_docs_config_check_fails_on_drift(tmp_path: Path) -> None:
    out = tmp_path / "CONFIGURATION.md"
    out.write_text("# stale\n", encoding="utf-8")
    result = runner.invoke(app, ["docs", "config", "--check", "--out", str(out)])
    assert result.exit_code == 1
    assert "out of date" in result.output
