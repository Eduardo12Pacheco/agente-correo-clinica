"""CLI smoke tests for the T1 command surface."""

from typer.testing import CliRunner

from clinic_email_agent.adapters.cli.main import app


def test_version_command_prints_name_and_version() -> None:
    result = CliRunner().invoke(app, ["version"])

    assert result.exit_code == 0
    assert result.stdout.startswith("clinic-mail ")
    assert "0.1.0" in result.stdout


def test_help_lists_version_command() -> None:
    result = CliRunner().invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "version" in result.stdout
