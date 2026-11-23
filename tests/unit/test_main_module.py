"""The module entry point must behave like the console script."""

import runpy
import sys

import pytest


def test_python_dash_m_runs_the_cli(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["clinic-mail", "version"])

    with pytest.raises(SystemExit) as excinfo:
        runpy.run_module("clinic_email_agent", run_name="__main__")

    assert excinfo.value.code == 0
    assert "clinic-mail " in capsys.readouterr().out
