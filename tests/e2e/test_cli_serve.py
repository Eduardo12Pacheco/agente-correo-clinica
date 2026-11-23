"""`clinic-mail serve` smoke test: health, UI fallback and loopback binding (T16)."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

pytestmark = pytest.mark.e2e

REPO_ROOT = Path(__file__).resolve().parents[2]
PORT = 23090


def _free_port(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        return sock.connect_ex(("127.0.0.1", port)) != 0


def _wait(url: str, *, timeout: float = 30.0) -> httpx.Response:
    deadline = time.monotonic() + timeout
    last: Exception | None = None
    while time.monotonic() < deadline:
        try:
            response = httpx.get(url, timeout=2.0)
            if response.status_code < 500:
                return response
        except Exception as exc:
            last = exc
        time.sleep(0.2)
    raise AssertionError(f"server did not answer {url}: {last}")


def test_serve_starts_health_and_ui_fallback(
    clinic_home: Path, run_cli: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    assert _free_port(PORT), f"port {PORT} is already in use"
    env = os.environ.copy()
    env["CLINIC_HOME"] = str(clinic_home)
    env["CLINIC_ADMIN_PASSWORD"] = "e2e-demo-password"
    env["CLINIC_LLM_PROVIDER"] = "fake"
    process = subprocess.Popen(  # noqa: S603 - fixed interpreter and argv
        [
            sys.executable,
            "-m",
            "clinic_email_agent",
            "serve",
            "--port",
            str(PORT),
            "--model",
            "fake",
        ],
        cwd=REPO_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        health = _wait(f"http://127.0.0.1:{PORT}/api/v1/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        root = _wait(f"http://127.0.0.1:{PORT}/")
        assert root.status_code == 200
        assert "text/html" in root.headers["content-type"]
        listening = subprocess.run(
            ["ss", "-ltn"],
            capture_output=True,
            text=True,
            check=False,
        ).stdout
        assert f"127.0.0.1:{PORT}" in listening
        assert f"0.0.0.0:{PORT}" not in listening
    finally:
        process.terminate()
        try:
            output = process.communicate(timeout=15)[0]
        except subprocess.TimeoutExpired:
            process.kill()
            output = process.communicate()[0]
        assert "Traceback" not in output, output
