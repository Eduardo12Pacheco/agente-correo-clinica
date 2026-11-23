"""CLI seed command: counts, demo users and idempotency (T8, S61)."""

from __future__ import annotations

import os
from pathlib import Path

from typer.testing import CliRunner

from clinic_email_agent.adapters.cli.main import app


def test_seed_command_prints_counts_and_demo_passwords_once() -> None:
    runner = CliRunner()

    first = runner.invoke(app, ["seed", "--demo-users"])
    assert first.exit_code == 0, first.output
    assert "60 patients" in first.stdout
    assert "90 appointments" in first.stdout
    assert "recepcion:" in first.stdout
    assert "clinician:" in first.stdout
    assert "admin:" in first.stdout

    second = runner.invoke(app, ["seed", "--demo-users"])
    assert second.exit_code == 0, second.output
    assert "already seeded" in second.stdout
    assert "recepcion:" not in second.stdout
    assert "clinician:" not in second.stdout
    assert "admin:" not in second.stdout


def test_seed_command_creates_the_database_under_clinic_home() -> None:
    runner = CliRunner()

    result = runner.invoke(app, ["seed"])

    assert result.exit_code == 0, result.output
    home = Path(os.environ["CLINIC_HOME"])
    assert (home / "clinic.sqlite").exists()


def test_seed_reset_requires_confirmation_and_recreates_the_store() -> None:
    runner = CliRunner()
    assert runner.invoke(app, ["seed"]).exit_code == 0

    refused = runner.invoke(app, ["seed", "--reset"])
    assert refused.exit_code != 0

    reset = runner.invoke(app, ["seed", "--reset", "--yes"])
    assert reset.exit_code == 0, reset.output
    assert "60 patients" in reset.stdout
    assert "already seeded" not in reset.stdout


def test_seed_help_lists_all_options() -> None:
    result = CliRunner().invoke(app, ["seed", "--help"])

    assert result.exit_code == 0
    assert "--demo-users" in result.stdout
    assert "--password-env" in result.stdout
    assert "--reset" in result.stdout
    assert "--yes" in result.stdout
