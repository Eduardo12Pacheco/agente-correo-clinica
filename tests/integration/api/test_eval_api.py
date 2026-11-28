"""POST /eval/runs starts a background fake-model run (T21, S64)."""

from __future__ import annotations

from datetime import datetime
from typing import Any


def test_eval_run_requires_admin(api) -> None:
    api.login("recepcion")
    response = api.client.post("/api/v1/eval/runs", json={"only": ["SC-001"]}, headers=api.csrf())
    assert response.status_code == 403, response.text


def test_admin_starts_a_run_and_results_are_persisted(api) -> None:
    api.login("admin")
    response = api.client.post("/api/v1/eval/runs", json={"only": ["SC-001"]}, headers=api.csrf())
    assert response.status_code == 202, response.text
    assert datetime.fromisoformat(response.json()["started_at"]) == api.container.clock.now()
    run_id = response.json()["id"]

    def finished() -> dict[str, Any] | None:
        detail = api.client.get(f"/api/v1/eval/runs/{run_id}")
        assert detail.status_code == 200, detail.text
        payload = detail.json()
        return payload if payload["run"]["summary"] else None

    payload = api.wait_for(finished, timeout=90.0)
    assert payload["run"]["summary"]["scenarios_total"] == 1
    assert payload["run"]["summary"]["scenarios_passed"] == 1
    assert [item["scenario_id"] for item in payload["results"]] == ["SC-001"]
    assert payload["results"][0]["passed"] is True
    assert payload["results"][0]["detail"]["title"] == "Precio de limpieza dental"
    assert payload["results"][0]["detail"]["adversarial"] is False
