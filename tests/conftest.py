"""Shared pytest configuration and safety rails."""

import socket
from collections.abc import Iterator
from pathlib import Path

import keyring
import pytest
from hypothesis import HealthCheck, settings
from keyring.backend import KeyringBackend
from keyring.errors import PasswordDeleteError
from typer import rich_utils as typer_rich_utils

settings.register_profile(
    "ci",
    derandomize=True,
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile("ci")

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})


@pytest.fixture(autouse=True)
def _block_non_loopback_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail fast when a test tries to reach the network (D49)."""
    real_connect = socket.socket.connect

    def guarded_connect(self: socket.socket, address: object) -> None:
        if self.family in (socket.AF_INET, socket.AF_INET6) and isinstance(address, tuple):
            host = str(address[0])
            if host not in _LOOPBACK_HOSTS:
                raise RuntimeError(f"network access blocked in tests: {host}")
        real_connect(self, address)  # type: ignore[arg-type]

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)


@pytest.fixture(autouse=True)
def _isolated_clinic_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Point every test at a throwaway data directory (D49)."""
    monkeypatch.setenv("CLINIC_HOME", str(tmp_path / "clinic-home"))


class _InMemoryKeyring(KeyringBackend):
    """Process-local credential store; tests never reach the OS keyring."""

    priority = 1  # overrides the base class property, which raises NotImplementedError

    def __init__(self) -> None:
        self._passwords: dict[tuple[str, str], str] = {}

    def set_password(self, service: str, username: str, password: str) -> None:
        self._passwords[(service, username)] = password

    def get_password(self, service: str, username: str) -> str | None:
        return self._passwords.get((service, username))

    def delete_password(self, service: str, username: str) -> None:
        try:
            del self._passwords[(service, username)]
        except KeyError as error:
            raise PasswordDeleteError("password not found") from error


@pytest.fixture(autouse=True)
def _in_memory_keyring() -> Iterator[None]:
    """Use a process-local keyring: CI runners have no usable OS credential store."""
    previous = keyring.get_keyring()
    keyring.set_keyring(_InMemoryKeyring())
    try:
        yield
    finally:
        keyring.set_keyring(previous)


@pytest.fixture(autouse=True)
def _plain_wide_cli_help(monkeypatch: pytest.MonkeyPatch) -> None:
    """Render Typer/Rich help as plain text at a fixed width.

    Typer reads GITHUB_ACTIONS, FORCE_COLOR and TERMINAL_WIDTH once at import,
    so a CI runner forces ANSI colour and a narrow layout. Pinning the values
    per test makes the assertions independent of the host environment.
    """
    monkeypatch.setattr(typer_rich_utils, "FORCE_TERMINAL", False)
    monkeypatch.setattr(typer_rich_utils, "MAX_WIDTH", 120)


def pytest_addoption(parser: pytest.Parser) -> None:
    """Register the snapshot-update flag used by the public API test (T14)."""
    parser.addoption(
        "--snapshot-update",
        action="store_true",
        default=False,
        help="Rewrite tests/fixtures/public_api.json from the current API.",
    )
