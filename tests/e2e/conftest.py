"""Subprocess helpers for the CLI end-to-end tests (T14)."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
CORPUS = REPO_ROOT / "corpus" / "eml"


@pytest.fixture
def run_cli() -> Callable[..., subprocess.CompletedProcess[str]]:
    def runner(home: Path, *args: str, timeout: float = 180.0) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["CLINIC_HOME"] = str(home)
        env.pop("CLINIC_LLM_PROVIDER", None)
        return subprocess.run(  # noqa: S603 - fixed interpreter and argv
            [sys.executable, "-m", "clinic_email_agent", *args],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )

    return runner


@pytest.fixture(scope="module")
def clinic_home(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A seeded data directory with the fake KB index, shared by one module."""
    home = tmp_path_factory.mktemp("clinic-e2e-home")
    env = os.environ.copy()
    env["CLINIC_HOME"] = str(home)
    for args in (
        ("seed", "--demo-users", "--password-env", "CLINIC_E2E_PASSWORD"),
        ("kb", "index", "--embed", "fake"),
    ):
        env["CLINIC_E2E_PASSWORD"] = "e2e-demo-password"
        result = subprocess.run(  # noqa: S603 - fixed interpreter and argv
            [sys.executable, "-m", "clinic_email_agent", *args],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
        assert result.returncode == 0, result.stderr + result.stdout
    return home
