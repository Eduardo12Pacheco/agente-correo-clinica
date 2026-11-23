"""Auth, CSRF, roles, OpenAPI coverage and readiness (S51, D35/D36)."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

PASSWORD = "api-demo-password"

PUBLIC = {
    ("GET", "/api/v1/health"),
    ("GET", "/api/v1/ready"),
    ("POST", "/api/v1/auth/login"),
}

# The full REST table of the plan (Architecture; T16 scope). The eval router
# only exposes the two GET routes until T21 adds POST /eval/runs.
EXPECTED_ROUTES: frozenset[tuple[str, str]] = frozenset(
    {
        ("GET", "/api/v1/health"),
        ("GET", "/api/v1/ready"),
        ("POST", "/api/v1/auth/login"),
        ("POST", "/api/v1/auth/logout"),
        ("GET", "/api/v1/auth/me"),
        ("GET", "/api/v1/status"),
        ("GET", "/api/v1/threads"),
        ("GET", "/api/v1/threads/{thread_id}"),
        ("POST", "/api/v1/threads/{thread_id}/take"),
        ("POST", "/api/v1/threads/{thread_id}/release"),
        ("POST", "/api/v1/threads/{thread_id}/close"),
        ("POST", "/api/v1/threads/{thread_id}/move"),
        ("GET", "/api/v1/messages/{message_id}/source"),
        ("GET", "/api/v1/drafts"),
        ("GET", "/api/v1/drafts/{draft_id}"),
        ("PUT", "/api/v1/drafts/{draft_id}"),
        ("POST", "/api/v1/drafts/{draft_id}/approve"),
        ("POST", "/api/v1/drafts/{draft_id}/reject"),
        ("GET", "/api/v1/patients"),
        ("GET", "/api/v1/patients/{patient_id}"),
        ("GET", "/api/v1/patients/{patient_id}/clinical"),
        ("POST", "/api/v1/channels/simulator/emails"),
        ("POST", "/api/v1/channels/simulator/emails/raw"),
        ("GET", "/api/v1/channels/simulator/mailbox"),
        ("GET", "/api/v1/channels/simulator/scenarios"),
        ("POST", "/api/v1/channels/simulator/scenarios/{scenario_id}/send"),
        ("GET", "/api/v1/mail/accounts"),
        ("PUT", "/api/v1/mail/accounts/{account_id}"),
        ("POST", "/api/v1/mail/accounts/{account_id}/test"),
        ("PUT", "/api/v1/mail/accounts/{account_id}/secret"),
        ("GET", "/api/v1/settings"),
        ("PUT", "/api/v1/settings"),
        ("GET", "/api/v1/policy"),
        ("GET", "/api/v1/audit"),
        ("GET", "/api/v1/audit/verify"),
        ("GET", "/api/v1/audit/export.csv"),
        ("GET", "/api/v1/traces"),
        ("GET", "/api/v1/traces/{trace_id}"),
        ("GET", "/api/v1/eval/runs"),
        ("GET", "/api/v1/eval/runs/{run_id}"),
        ("GET", "/api/v1/kb/documents"),
        ("GET", "/api/v1/kb/internal/search"),
        ("GET", "/api/v1/sla/summary"),
        ("POST", "/api/v1/privacy/erase/{patient_id}"),
        ("GET", "/api/v1/events"),
    }
)

_PATH_PARAMS: dict[str, str] = {
    "thread_id": "00000000-0000-0000-0000-000000000000",
    "message_id": "00000000-0000-0000-0000-000000000000",
    "draft_id": "00000000-0000-0000-0000-000000000000",
    "patient_id": "P0007",
    "account_id": "sim",
    "scenario_id": "A01",
    "trace_id": "00000000-0000-0000-0000-000000000000",
    "run_id": "00000000-0000-0000-0000-000000000000",
}


def _url(path: str) -> str:
    for name, value in _PATH_PARAMS.items():
        path = path.replace("{" + name + "}", value)
    return path


def test_openapi_contains_every_rest_route(app) -> None:
    schema = app.openapi()
    actual = {
        (method.upper(), path)
        for path, operations in schema["paths"].items()
        for method in operations
    }
    assert actual >= EXPECTED_ROUTES


def test_health_and_ready(app) -> None:
    with TestClient(app) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert health.headers["X-Content-Type-Options"] == "nosniff"
        assert "default-src 'self'" in health.headers["Content-Security-Policy"]
        ready = client.get("/api/v1/ready")
        assert ready.status_code == 200
        assert ready.json()["db"] == "ok"
        assert ready.json()["migrations"] == "ok"


def test_ready_reports_503_when_migrations_are_behind(app, monkeypatch: pytest.MonkeyPatch) -> None:
    import clinic_email_agent.adapters.api.routers.status as status_router

    monkeypatch.setattr(status_router, "is_up_to_date", lambda engine: False)
    with TestClient(app) as client:
        response = client.get("/api/v1/ready")
        assert response.status_code == 503
        assert response.headers["content-type"].startswith("application/problem+json")
        assert response.json()["code"] == "not_ready"


def test_every_protected_route_requires_a_session(api) -> None:
    client = api.client
    for method, path in sorted(EXPECTED_ROUTES):
        if (method, path) in PUBLIC:
            continue
        response = client.request(method, _url(path), json={})
        assert response.status_code == 401, f"{method} {path} -> {response.status_code}"
        assert response.headers["content-type"].startswith("application/problem+json")
        assert response.json()["title"] == "Authentication required"


def test_login_sets_hardened_cookie_and_me_returns_csrf(api) -> None:
    response = api.client.post(
        "/api/v1/auth/login", json={"username": "recepcion", "password": PASSWORD}
    )
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "clinic_session=" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    me = api.client.get("/api/v1/auth/me")
    assert me.status_code == 200
    payload = me.json()
    assert payload["username"] == "recepcion"
    assert payload["role"] == "recepcion"
    assert len(payload["csrf_token"]) >= 32


def test_logout_requires_valid_csrf_and_invalidates_the_token(api) -> None:
    api.login("recepcion")
    assert api.client.post("/api/v1/auth/logout").status_code == 403
    assert (
        api.client.post(
            "/api/v1/auth/logout", headers={"X-CSRF-Token": "not-the-token"}
        ).status_code
        == 403
    )
    assert api.client.post("/api/v1/auth/logout", headers=api.csrf()).status_code == 204
    assert api.client.get("/api/v1/auth/me").status_code == 401


def test_login_rate_limit_returns_429_with_retry_after(api) -> None:
    for _ in range(5):
        response = api.client.post(
            "/api/v1/auth/login", json={"username": "recepcion", "password": "wrong"}
        )
        assert response.status_code == 401
    limited = api.client.post(
        "/api/v1/auth/login", json={"username": "recepcion", "password": "wrong"}
    )
    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) >= 1
    assert limited.json()["code"] == "login_rate_limited"


def _login_as(api, username: str) -> None:
    api.login(username)


@pytest.mark.parametrize(
    ("username", "method", "path", "body", "expected"),
    [
        ("recepcion", "GET", "/api/v1/status", None, 200),
        ("clinician", "GET", "/api/v1/status", None, 200),
        ("admin", "GET", "/api/v1/status", None, 200),
        ("recepcion", "GET", "/api/v1/patients/P0007/clinical", None, 403),
        ("admin", "GET", "/api/v1/patients/P0007/clinical", None, 403),
        ("clinician", "GET", "/api/v1/patients/P0007/clinical", None, 200),
        ("recepcion", "GET", "/api/v1/patients/P0007", None, 200),
        ("clinician", "GET", "/api/v1/patients/P0007", None, 200),
        ("recepcion", "GET", "/api/v1/threads", None, 200),
        ("recepcion", "GET", "/api/v1/drafts", None, 200),
        ("recepcion", "GET", "/api/v1/patients", None, 200),
        ("recepcion", "GET", "/api/v1/audit", None, 200),
        ("recepcion", "GET", "/api/v1/traces", None, 200),
        ("recepcion", "GET", "/api/v1/eval/runs", None, 200),
        ("recepcion", "GET", "/api/v1/kb/documents", None, 200),
        ("recepcion", "GET", "/api/v1/policy", None, 200),
        ("recepcion", "GET", "/api/v1/settings", None, 200),
        ("recepcion", "GET", "/api/v1/mail/accounts", None, 403),
        ("admin", "GET", "/api/v1/mail/accounts", None, 200),
        ("recepcion", "PUT", "/api/v1/settings", {"autosend_threshold": 0.9}, 403),
        ("clinician", "PUT", "/api/v1/settings", {"autosend_threshold": 0.9}, 403),
        ("admin", "PUT", "/api/v1/settings", {"autosend_threshold": 0.9}, 200),
        ("recepcion", "PUT", "/api/v1/mail/accounts/sim/secret", {"secret": "x"}, 403),
        ("recepcion", "GET", "/api/v1/audit/verify", None, 403),
        ("clinician", "GET", "/api/v1/audit/verify", None, 403),
        ("admin", "GET", "/api/v1/audit/verify", None, 200),
        ("recepcion", "POST", "/api/v1/privacy/erase/P0060", {}, 403),
        ("clinician", "POST", "/api/v1/privacy/erase/P0060", {}, 403),
        ("admin", "POST", "/api/v1/privacy/erase/P0060", {}, 200),
        ("recepcion", "GET", "/api/v1/kb/internal/search?q=protocolo", None, 200),
        ("clinician", "POST", "/api/v1/threads/unknown/take", {}, 404),
    ],
)
def test_role_matrix(api, username: str, method: str, path: str, body: Any, expected: int) -> None:
    _login_as(api, username)
    headers = api.csrf() if method != "GET" else {}
    response = api.client.request(method, path, json=body, headers=headers)
    assert response.status_code == expected, response.text


NON_GET_PROTECTED = sorted(
    (method, path)
    for method, path in EXPECTED_ROUTES
    if method != "GET" and (method, path) not in PUBLIC
)


@pytest.mark.parametrize(("method", "path"), NON_GET_PROTECTED)
def test_every_non_get_route_requires_csrf(logged, method: str, path: str) -> None:
    missing = logged.client.request(method, _url(path), json={})
    assert missing.status_code == 403, f"{method} {path} -> {missing.status_code}"
    assert missing.headers["content-type"].startswith("application/problem+json")
    assert missing.json()["code"] == "csrf_failed"
    invalid = logged.client.request(
        method, _url(path), json={}, headers={"X-CSRF-Token": "invalid-token"}
    )
    assert invalid.status_code == 403, f"{method} {path} -> {invalid.status_code}"
    assert invalid.json()["code"] == "csrf_failed"


def test_auth_events_are_audited_without_secrets(api) -> None:
    api.client.post("/api/v1/auth/login", json={"username": "recepcion", "password": "wrong"})
    api.login("recepcion")
    csrf = api.csrf()
    api.client.post("/api/v1/auth/logout", headers=csrf)
    api.login("recepcion")
    events = api.client.get("/api/v1/audit", params={"limit": 200}).json()["items"]
    names = {item["event"] for item in events}
    assert {"auth.failed", "auth.login", "auth.logout"} <= names
    assert "wrong" not in str(events)
    assert "api-demo-password" not in str(events)
