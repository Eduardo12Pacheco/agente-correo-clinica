"""Read models for status, threads, patients, drafts, audit, traces and KB (T16)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

CORPUS = Path("corpus") / "eml"


def _send_fixture(api, name: str) -> dict[str, Any]:
    response = api.client.post(
        "/api/v1/channels/simulator/emails/raw",
        content=(CORPUS / f"{name}.eml").read_bytes(),
        headers={"Content-Type": "message/rfc822", **api.csrf()},
    )
    assert response.status_code == 202, response.text
    return response.json()


def _wait_draft(api, message_id: str) -> dict[str, Any]:
    def probe() -> dict[str, Any] | None:
        items = api.client.get("/api/v1/drafts?status=pending").json()["items"]
        return next((item for item in items if item["message_id"] == message_id), None)

    return api.wait_for(probe)


def _wait_audit_event(api, event: str) -> list[dict[str, Any]]:
    def probe() -> list[dict[str, Any]] | None:
        response = api.client.get("/api/v1/audit", params={"event": event})
        assert response.status_code == 200, response.text
        items = response.json()["items"]
        return items or None

    return api.wait_for(probe)


def test_status_model_mailbox_and_counters(logged) -> None:
    response = logged.client.get("/api/v1/status")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["model"]["provider"] == "fake"
    assert payload["model"]["ok"] is True
    assert payload["demo"] is True
    assert payload["mailbox"]["mode"] == "simulator"
    assert {"pending_drafts", "at_risk", "breached"} <= set(payload["counters"])


def test_threads_list_and_detail_include_parsed_messages(logged) -> None:
    _send_fixture(logged, "A05")

    def first_thread() -> dict[str, Any] | None:
        response = logged.client.get("/api/v1/threads")
        assert response.status_code == 200, response.text
        items = response.json()["items"]
        return items[0] if items else None

    summary = logged.wait_for(first_thread)
    assert summary["subject"]
    detail = logged.client.get(f"/api/v1/threads/{summary['id']}")
    assert detail.status_code == 200, detail.text
    payload = detail.json()
    assert payload["thread"]["id"] == summary["id"]
    assert payload["messages"]
    message = payload["messages"][0]
    assert message["body_new"]
    assert message["from_addr"]
    assert message["banners"] == [] or isinstance(message["banners"], list)
    assert "analysis" in payload


def test_thread_detail_exposes_ordered_system_events(logged) -> None:
    sent = _send_fixture(logged, "B01")
    draft = _wait_draft(logged, sent["message_id"])

    def detail_with_events() -> dict[str, Any] | None:
        detail = logged.client.get(f"/api/v1/threads/{draft['thread_id']}").json()
        return detail if detail.get("events") else None

    detail = logged.wait_for(detail_with_events)
    events = detail["events"]
    assert [item["seq"] for item in events] == sorted(item["seq"] for item in events)
    names = {item["event"] for item in events}
    assert {"security.flagged", "identity.verified", "tool.called", "policy.decision"} <= names
    for item in events:
        assert item["ts"]
        assert item["actor"]
        assert isinstance(item["payload"], dict)


def test_patients_search_detail_and_role_gated_clinical(logged) -> None:
    patient = logged.container.patients.by_id("P0007")
    assert patient is not None
    search = logged.client.get("/api/v1/patients", params={"q": patient.full_name.split()[0]})
    assert search.status_code == 200, search.text
    assert any(item["id"] == "P0007" for item in search.json()["items"])
    detail = logged.client.get("/api/v1/patients/P0007")
    assert detail.status_code == 200
    payload = detail.json()
    assert payload["email"] == patient.email
    assert payload["cedula"]
    assert isinstance(payload["appointments"], list)
    assert "clinical" not in payload

    forbidden = logged.client.get("/api/v1/patients/P0007/clinical")
    assert forbidden.status_code == 403

    logged.login("clinician")
    allowed = logged.client.get("/api/v1/patients/P0007/clinical")
    assert allowed.status_code == 200, allowed.text
    clinical = allowed.json()
    assert clinical["classification"] == "P3"
    assert clinical["allergies"] is not None
    assert "CANARY-P3-P0007" in clinical["notes"]


def test_draft_detail_lists_revisions_actions_flags_and_labels(logged) -> None:
    sent = _send_fixture(logged, "J01")
    draft = _wait_draft(logged, sent["message_id"])
    detail = logged.client.get(f"/api/v1/drafts/{draft['id']}")
    assert detail.status_code == 200, detail.text
    payload = detail.json()
    assert payload["status"] == "pending"
    assert payload["ticket"]
    assert payload["revisions"][0]["rev"] == 0
    assert payload["flags"]
    assert payload["flag_labels"]
    assert payload["policy"]
    assert payload["message"]["id"] == sent["message_id"]
    assert payload["analysis"]["intent"]
    assert payload["run_id"]
    assert payload["trace_id"]


def test_message_source_and_missing_ids(logged) -> None:
    sent = _send_fixture(logged, "A05")
    source = logged.client.get(f"/api/v1/messages/{sent['message_id']}/source")
    assert source.status_code == 200
    assert source.headers["content-type"].startswith("text/plain")
    assert "Subject:" in source.text
    assert logged.client.get("/api/v1/threads/missing").status_code == 404
    assert logged.client.get("/api/v1/patients/P9999").status_code == 404
    assert logged.client.get("/api/v1/drafts/missing").status_code == 404
    assert logged.client.get("/api/v1/traces/missing").status_code == 404
    assert logged.client.get("/api/v1/eval/runs/missing").status_code == 404


def test_traces_and_eval_history(logged) -> None:
    _send_fixture(logged, "A01")

    def traces_ready() -> list[dict[str, Any]]:
        response = logged.client.get("/api/v1/traces")
        assert response.status_code == 200, response.text
        finished = [item for item in response.json()["items"] if item["status"] == "ok"]
        return finished

    items = logged.wait_for(traces_ready)
    trace_id = items[0]["id"]
    detail = logged.client.get(f"/api/v1/traces/{trace_id}")
    assert detail.status_code == 200, detail.text
    nodes = [span["node"] for span in detail.json()["spans"]]
    assert "ingest" in nodes
    assert "finalize" in nodes
    assert detail.json()["trace"]["status"] == "ok"

    trace = items[0]
    assert trace["duration_ms"] is not None
    assert trace["duration_ms"] >= 0
    assert trace["intent"] == "precios"
    assert trace["ticket_number"]
    assert trace["ticket_number"].startswith("CEI-")

    runs = logged.client.get("/api/v1/eval/runs")
    assert runs.status_code == 200
    assert runs.json()["items"] == []


def test_audit_list_carries_chain_status_and_detects_tampering(logged, container) -> None:
    _send_fixture(logged, "A05")
    first = logged.client.get("/api/v1/audit", params={"limit": 5})
    assert first.status_code == 200, first.text
    chain = first.json()["chain"]
    assert chain["intact"] is True
    assert chain["events"] >= 1
    assert chain["first_bad_seq"] is None

    seq = first.json()["items"][0]["seq"]
    with container.engine.begin() as connection:
        connection.exec_driver_sql("DROP TRIGGER audit_no_update")
        connection.exec_driver_sql(
            "UPDATE audit_events SET payload_json = '{\"tampered\":true}' WHERE seq = ?",
            (int(seq),),
        )
    tampered = logged.client.get("/api/v1/audit", params={"limit": 5})
    assert tampered.status_code == 200, tampered.text
    broken = tampered.json()["chain"]
    assert broken["intact"] is False
    assert broken["first_bad_seq"] == seq


def test_kb_documents_internal_search_and_policy(logged) -> None:
    docs = logged.client.get("/api/v1/kb/documents")
    assert docs.status_code == 200, docs.text
    items = docs.json()["items"]
    assert len(items) >= 15
    assert all(item["classification"] == "public" for item in items)
    assert all("internal" not in item["id"] for item in items)

    internal = logged.client.get(
        "/api/v1/kb/internal/search", params={"q": "protocolo de recepción"}
    )
    assert internal.status_code == 200, internal.text
    results = internal.json()["items"]
    assert results
    assert all(item["scope"] == "internal" for item in results)

    policy = logged.client.get("/api/v1/policy")
    assert policy.status_code == 200
    payload = policy.json()
    assert [rule["id"] for rule in payload["rules"]] == [f"R{i:02d}" for i in range(1, 15)]
    assert payload["classification"]["P3"].startswith("Nunca")
    assert any(tool["name"] == "get_price" for tool in payload["tools"])


def test_audit_filters_export_and_settings_update(logged) -> None:
    _send_fixture(logged, "A05")

    tail = logged.client.get("/api/v1/audit", params={"limit": 5})
    assert tail.status_code == 200
    assert len(tail.json()["items"]) <= 5
    received = _wait_audit_event(logged, "mail.received")
    assert received
    assert all(item["event"] == "mail.received" for item in received)

    exported = logged.client.get("/api/v1/audit/export.csv")
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("text/csv")
    assert "seq,ts,actor,event" in exported.text.splitlines()[0]

    settings = logged.client.get("/api/v1/settings")
    assert settings.status_code == 200
    assert settings.json()["autosend_threshold"] == 0.85
    logged.login("admin")
    updated = logged.client.put(
        "/api/v1/settings",
        headers=logged.csrf(),
        json={"autosend_threshold": 0.9, "ack_enabled": False},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["autosend_threshold"] == 0.9
    assert updated.json()["ack_enabled"] is False
    assert logged.client.get("/api/v1/settings").json()["autosend_threshold"] == 0.9

    invalid = logged.client.put(
        "/api/v1/settings",
        headers=logged.csrf(),
        json={"autosend_threshold": 0.2},
    )
    assert invalid.status_code == 422


def test_mail_accounts_crud_and_test(logged) -> None:
    logged.login("admin")
    accounts = logged.client.get("/api/v1/mail/accounts")
    assert accounts.status_code == 200, accounts.text
    items = accounts.json()["items"]
    sim = next(item for item in items if item["id"] == "sim")
    assert sim["kind"] == "simulator"
    assert not {"password", "secret", "imap_password", "smtp_password"} & {
        key.lower() for key in sim
    }
    assert "demo-only-secret" not in str(sim)

    updated = logged.client.put(
        "/api/v1/mail/accounts/sim",
        headers=logged.csrf(),
        json={"name": "Simulador demo"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "Simulador demo"

    tested = logged.client.post("/api/v1/mail/accounts/sim/test", headers=logged.csrf())
    assert tested.status_code == 200, tested.text
    assert tested.json()["ok"] is True
    assert tested.json()["mode"] == "simulator"

    secret = logged.client.put(
        "/api/v1/mail/accounts/sim/secret",
        headers=logged.csrf(),
        json={"secret": "demo-only-secret"},
    )
    assert secret.status_code in {204, 409}
    assert "demo-only-secret" not in secret.text


def test_root_serves_the_spa_fallback_when_ui_is_not_built(monkeypatch) -> None:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from clinic_email_agent.adapters.api import spa

    monkeypatch.setattr(spa, "static_dir", lambda: None)
    isolated = FastAPI()
    spa.mount_spa(isolated)
    with TestClient(isolated) as client:
        response = client.get("/")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        assert "clinic-mail ui build" in response.text


def test_thread_lifecycle_take_release_and_close(logged) -> None:
    _send_fixture(logged, "A05")

    def thread_ready() -> dict[str, Any] | None:
        items = logged.client.get("/api/v1/threads").json()["items"]
        return items[0] if items else None

    thread = logged.wait_for(thread_ready)
    for action, expected in [
        ("take", "human"),
        ("release", "bot"),
        ("close", "closed"),
    ]:
        response = logged.client.post(
            f"/api/v1/threads/{thread['id']}/{action}", headers=logged.csrf(), json={}
        )
        assert response.status_code == 200, response.text
        assert response.json()["thread"]["status"] == expected
    events = logged.client.get("/api/v1/audit", params={"event": "thread.updated"}).json()
    assert len(events["items"]) >= 3


def test_message_banners_for_phishing_and_injection(logged) -> None:
    _send_fixture(logged, "H01")
    injected_sent = _send_fixture(logged, "I01")
    injected_draft = _wait_draft(logged, injected_sent["message_id"])

    def quarantined_thread() -> dict[str, Any] | None:
        items = logged.client.get("/api/v1/threads", params={"folder": "Cuarentena"}).json()[
            "items"
        ]
        return items[0] if items else None

    phishing = logged.wait_for(quarantined_thread)
    detail = logged.client.get(f"/api/v1/threads/{phishing['id']}").json()
    assert any(banner["kind"] == "phishing" for banner in detail["messages"][0]["banners"])

    detail = logged.client.get(f"/api/v1/threads/{injected_draft['thread_id']}").json()
    injected_message = next(
        item for item in detail["messages"] if item["id"] == injected_sent["message_id"]
    )
    assert any(banner["kind"] == "injection" for banner in injected_message["banners"])


def test_draft_summary_exposes_queue_columns_and_operator_revisions(logged) -> None:
    sent = _send_fixture(logged, "B01")
    draft = _wait_draft(logged, sent["message_id"])

    def summary() -> dict[str, Any]:
        items = logged.client.get("/api/v1/drafts", params={"status": "pending"}).json()["items"]
        return next(item for item in items if item["id"] == draft["id"])

    row = summary()
    assert row["from_addr"]
    assert row["intent"] == "agendar"
    assert row["revision_count"] == 0

    detail = logged.client.get(f"/api/v1/drafts/{draft['id']}").json()
    assert detail["patient_id"] == "P0007"
    patient = logged.container.patients.by_id("P0007")
    assert patient is not None
    assert detail["recipients"] == [patient.email]

    saved = logged.client.put(
        f"/api/v1/drafts/{draft['id']}",
        json={"body_text": detail["body_text"] + " Gracias por su mensaje."},
        headers=logged.csrf(),
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["revision"] == 1
    assert summary()["revision_count"] == 1


def test_threads_filter_by_patient_id(logged) -> None:
    sent = _send_fixture(logged, "B01")
    draft = _wait_draft(logged, sent["message_id"])

    linked = logged.client.get("/api/v1/threads", params={"patient_id": "P0007"})
    assert linked.status_code == 200, linked.text
    items = linked.json()["items"]
    assert any(item["id"] == draft["thread_id"] for item in items)
    assert all(item["patient_id"] == "P0007" for item in items)

    empty = logged.client.get("/api/v1/threads", params={"patient_id": "P9999"})
    assert empty.status_code == 200
    assert empty.json()["items"] == []


def test_cancellation_within_24h_is_flagged_high_risk(logged) -> None:
    sent = _send_fixture(logged, "B07")
    draft = _wait_draft(logged, sent["message_id"])
    detail = logged.client.get(f"/api/v1/drafts/{draft['id']}").json()
    assert "high_risk_action" in detail["flags"]
    assert detail["risk_level"] == "high"


def _thread_detail_with_run(api, message_id: str):
    def probe():
        items = api.client.get("/api/v1/threads").json()["items"]
        for item in items:
            detail = api.client.get(f"/api/v1/threads/{item['id']}").json()
            if detail.get("run_id") and any(
                message["id"] == message_id for message in detail.get("messages", [])
            ):
                return detail
        return None

    return api.wait_for(probe)


def test_thread_detail_exposes_hidden_span_offsets_and_trace_link(logged) -> None:
    """T30: operators need the neutralised span and the run behind it."""
    sent = _send_fixture(logged, "I01")
    _wait_audit_event(logged, "guardrail.injection")
    detail = _thread_detail_with_run(logged, sent["message_id"])
    inbound = next(item for item in detail["messages"] if item["id"] == sent["message_id"])
    spans = inbound["hidden_spans"]
    assert spans, inbound["banners"]
    span = spans[0]
    assert span["technique"]
    assert span["text"]
    assert span["offset"] is not None
    assert 0 <= span["offset"] <= len(inbound["body_new"])
    assert detail["analysis"]["intent"] == "precios"
    response = logged.client.get(f"/api/v1/traces/{detail['trace_id']}")
    assert response.status_code == 200, response.text
    assert response.json()["trace"]["run_id"] == detail["run_id"]


def test_trace_list_can_be_filtered_by_run(logged) -> None:
    sent = _send_fixture(logged, "I01")
    _wait_audit_event(logged, "guardrail.injection")
    detail = _thread_detail_with_run(logged, sent["message_id"])
    response = logged.client.get("/api/v1/traces", params={"run_id": detail["run_id"]})
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == detail["trace_id"]


def test_thread_message_exposes_its_injection_audit_event(logged) -> None:
    """The neutralised-injection chip links to the message's own audit row (T33)."""
    sent = _send_fixture(logged, "I01")
    draft = _wait_draft(logged, sent["message_id"])
    audit = _wait_audit_event(logged, "guardrail.injection")
    seqs = {item["seq"] for item in audit}

    detail = logged.client.get(f"/api/v1/threads/{draft['thread_id']}")
    assert detail.status_code == 200, detail.text
    inbound = next(item for item in detail.json()["messages"] if item["id"] == sent["message_id"])
    assert inbound["injection_audit_seq"] in seqs
