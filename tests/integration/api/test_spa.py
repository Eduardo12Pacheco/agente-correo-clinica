"""Regression tests for the SPA mount (built UI and source-checkout fallback)."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from clinic_email_agent.adapters.api import spa


def _app() -> FastAPI:
    app = FastAPI()
    spa.mount_spa(app)
    return app


def test_fallback_when_ui_is_not_built(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(spa, "static_dir", lambda: None)
    client = TestClient(_app())
    response = client.get("/")
    assert response.status_code == 200
    assert "UI not built" in response.text
    assert client.get("/bandeja").status_code == 200
    assert client.get("/api/v1/unknown").status_code == 404


def test_serves_built_ui_with_client_side_routes(monkeypatch, tmp_path: Path) -> None:
    static = tmp_path / "static"
    assets = static / "assets"
    assets.mkdir(parents=True)
    (static / "index.html").write_text("<html><title>Ceibo</title></html>", encoding="utf-8")
    (static / "theme-init.js").write_text("/* theme */", encoding="utf-8")
    (assets / "app.js").write_text("console.log('ok')", encoding="utf-8")
    monkeypatch.setattr(spa, "static_dir", lambda: static)

    client = TestClient(_app())
    index = client.get("/")
    assert index.status_code == 200
    assert "<title>Ceibo</title>" in index.text
    assert client.get("/bandeja").text == index.text
    assert client.get("/assets/app.js").text == "console.log('ok')"
    assert client.get("/theme-init.js").text == "/* theme */"
    assert client.get("/api/v1/unknown").status_code == 404
    assert client.get("/../../etc/passwd").status_code == 200
