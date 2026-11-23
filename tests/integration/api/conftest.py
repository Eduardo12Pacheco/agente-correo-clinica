"""Shared fixtures for the REST/SSE integration tests (T16)."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from clinic_email_agent.adapters.api.app import create_app
from clinic_email_agent.adapters.api.auth import hash_password
from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.container import Container, build_container
from clinic_email_agent.adapters.persistence.repositories import SqlSeedStore
from clinic_email_agent.application.services.seeding import seed

PASSWORD = "api-demo-password"


@dataclass
class Api:
    """A logged-in API client plus the container behind it."""

    client: TestClient
    container: Container

    def login(self, username: str) -> dict[str, Any]:
        response = self.client.post(
            "/api/v1/auth/login", json={"username": username, "password": PASSWORD}
        )
        assert response.status_code == 200, response.text
        return response.json()

    def csrf(self) -> dict[str, str]:
        response = self.client.get("/api/v1/auth/me")
        assert response.status_code == 200, response.text
        return {"X-CSRF-Token": response.json()["csrf_token"]}

    def wait_for(self, probe: Callable[[], Any], *, timeout: float = 15.0) -> Any:
        deadline = time.monotonic() + timeout
        last: Any = None
        while time.monotonic() < deadline:
            last = probe()
            if last:
                return last
            time.sleep(0.05)
        raise AssertionError(f"condition not met within {timeout}s; last={last!r}")


@pytest.fixture
def container(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Container]:
    """A seeded container with the fake model, fake embeddings and simulator mail."""
    monkeypatch.setenv("CLINIC_TEST_PASSWORD", PASSWORD)
    settings = AgentSettings(
        home=tmp_path / "home",
        llm_provider="fake",
        embed_provider="fake",
        admin_password="api-admin-password",
    )
    settings.ensure_directories()
    seeder = build_container(settings)
    seed(
        store=SqlSeedStore(seeder.sessions),
        patients=seeder.patients,
        appointments=seeder.appointments,
        users=seeder.users,
        password_hasher=hash_password,
        demo_users=True,
        password_env="CLINIC_TEST_PASSWORD",
    )
    # Compose again after seeding so the policy layer knows the sensitive data,
    # exactly like a real ``clinic-mail seed`` followed by ``clinic-mail serve``.
    seeder.close()
    built = build_container(settings)
    try:
        yield built
    finally:
        built.close()


@pytest.fixture
def app(container: Container):
    """The FastAPI app with a short SSE heartbeat for the live tests."""
    return create_app(container, sse_heartbeat_s=1.0, sla_interval_s=3600.0)


@pytest.fixture
def api(app) -> Iterator[Api]:
    with TestClient(app) as client:
        yield Api(client=client, container=app.state.container)


@pytest.fixture
def logged(api: Api) -> Api:
    """An ``Api`` with a recepcion session already established."""
    api.login("recepcion")
    return api


@pytest.fixture
def http_login() -> Callable[[str, str], httpx.Client]:
    """Return a helper that builds a live HTTP client with a session cookie."""

    def factory(base_url: str, username: str = "recepcion") -> httpx.Client:
        client = httpx.Client(base_url=base_url, timeout=httpx.Timeout(20.0, read=20.0))
        response = client.post(
            "/api/v1/auth/login", json={"username": username, "password": PASSWORD}
        )
        assert response.status_code == 200, response.text
        return client

    return factory
