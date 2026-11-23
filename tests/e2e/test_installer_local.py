"""Local end-to-end checks for the shell installer and its release directory (T22, S70)."""

from __future__ import annotations

import hashlib
import io
import os
import socket
import subprocess
import sys
import tarfile
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e

REPO_ROOT = Path(__file__).resolve().parents[2]
INSTALLER = REPO_ROOT / "packaging" / "install.sh"
SERVER = REPO_ROOT / "scripts" / "serve_release_dir.py"
PORT = 23092
VERSION = "0.1.0"
ASSET = f"clinic-mail-{VERSION}-linux-x64.tar.gz"


def _free_port(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        return sock.connect_ex(("127.0.0.1", port)) != 0


def _bundle_tarball(destination: Path) -> bytes:
    payload = b"""#!/bin/sh
if [ "$1" = "version" ]; then
  echo "clinic-mail 0.1.0"
  exit 0
fi
echo "fake clinic-mail bundle"
"""
    info = tarfile.TarInfo("clinic-mail/clinic-mail")
    info.size = len(payload)
    info.mode = 0o755
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        archive.addfile(info, io.BytesIO(payload))
    data = buffer.getvalue()
    destination.write_bytes(data)
    return data


def _write_release(directory: Path) -> None:
    data = _bundle_tarball(directory / ASSET)
    digest = hashlib.sha256(data).hexdigest()
    (directory / "SHA256SUMS").write_text(f"{digest}  {ASSET}\n", encoding="utf-8")


@pytest.fixture
def release_server(tmp_path: Path):
    directory = tmp_path / "release"
    directory.mkdir()
    _write_release(directory)
    assert _free_port(PORT), f"port {PORT} is already in use"
    process = subprocess.Popen(  # noqa: S603 - fixed interpreter and argv
        [sys.executable, str(SERVER), "--directory", str(directory), "--port", str(PORT)],
        cwd=REPO_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if sock.connect_ex(("127.0.0.1", PORT)) == 0:
                break
        if process.poll() is not None:
            raise AssertionError(f"release server exited: {process.stdout.read()}")
        time.sleep(0.1)
    else:  # pragma: no cover - defensive
        process.kill()
        raise AssertionError("release server did not start")
    try:
        yield directory
    finally:
        process.terminate()
        process.wait(timeout=10)
        if process.stdout is not None:
            process.stdout.close()


def _installer_env(home: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["HOME"] = str(home)
    env["XDG_DATA_HOME"] = str(home / ".local" / "share")
    env["PATH"] = f"{home / '.local' / 'bin'}:{env.get('PATH', '')}"
    return env


def _run(*args: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed installer path
        ["bash", str(INSTALLER), *args],  # noqa: S607 - bash is on PATH
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


@pytest.mark.skipif(sys.platform != "linux", reason="the shell installer targets Linux/macOS")
def test_install_is_idempotent_and_uninstall_removes_everything(
    tmp_path: Path, release_server: Path
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    env = _installer_env(home)
    base_url = f"http://127.0.0.1:{PORT}"

    first = _run("--version", VERSION, "--base-url", base_url, "--yes", env=env)
    assert first.returncode == 0, first.stderr
    launcher = home / ".local" / "bin" / "clinic-mail"
    installed = home / ".local" / "share" / "agente-correo-clinica" / VERSION
    assert launcher.is_file() or launcher.is_symlink()
    assert (installed / "clinic-mail").is_file()
    version = subprocess.run(  # noqa: S603 - the launcher path is built by this test
        [str(launcher), "version"], capture_output=True, text=True, check=False
    )
    assert version.returncode == 0
    assert version.stdout.strip() == "clinic-mail 0.1.0"

    second = _run("--version", VERSION, "--base-url", base_url, "--yes", env=env)
    assert second.returncode == 0, second.stderr
    assert "already installed" in second.stdout.lower()

    uninstall = _run("--uninstall", "--yes", env=env)
    assert uninstall.returncode == 0, uninstall.stderr
    assert not launcher.exists()
    assert not (home / ".local" / "share" / "agente-correo-clinica").exists()


@pytest.mark.skipif(sys.platform != "linux", reason="the shell installer targets Linux/macOS")
def test_tampered_asset_is_rejected_and_nothing_is_installed(
    tmp_path: Path, release_server: Path
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    env = _installer_env(home)
    with (release_server / ASSET).open("ab") as handle:
        handle.write(b"tampered")

    result = _run(
        "--version",
        VERSION,
        "--base-url",
        f"http://127.0.0.1:{PORT}",
        "--yes",
        env=env,
    )

    assert result.returncode == 1
    assert "checksum" in result.stderr.lower()
    assert not (home / ".local" / "bin" / "clinic-mail").exists()
    assert not (home / ".local" / "share" / "agente-correo-clinica").exists()


@pytest.mark.skipif(sys.platform != "linux", reason="the shell installer targets Linux/macOS")
def test_check_only_reports_prerequisites_without_installing(
    tmp_path: Path, release_server: Path
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    env = _installer_env(home)
    del release_server

    result = _run("--check", env=env)

    assert result.returncode == 0, result.stderr
    assert "curl" in result.stdout.lower()
    assert not (home / ".local" / "bin" / "clinic-mail").exists()
