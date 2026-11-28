"""End-to-end REST flows with the fake model (S2, S22, S35, S37, S51)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

CORPUS = Path("corpus") / "eml"


def _fixture(name: str) -> bytes:
    return (CORPUS / f"{name}.eml").read_bytes()


def _send_fixture(api, name: str) -> dict[str, Any]:
    response = api.client.post(
        "/api/v1/channels/simulator/emails/raw",
        content=_fixture(name),
        headers={"Content-Type": "message/rfc822", **api.csrf()},
    )
    assert response.status_code == 202, response.text
    payload = response.json()
    assert payload["message_id"]
    assert payload["run_id"]
    return payload


def _drafts(api, query: str = "status=pending") -> list[dict[str, Any]]:
    response = api.client.get(f"/api/v1/drafts?{query}")
    assert response.status_code == 200, response.text
    return response.json()["items"]


def _draft_for(api, message_id: str, *, timeout: float = 15.0) -> dict[str, Any]:
    def probe() -> dict[str, Any] | None:
        for item in _drafts(api):
            if item["message_id"] == message_id:
                detail = api.client.get(f"/api/v1/drafts/{item['id']}")
                assert detail.status_code == 200, detail.text
                return detail.json()
        return None

    return api.wait_for(probe, timeout=timeout)


def _patient(api, patient_id: str) -> dict[str, Any]:
    response = api.client.get(f"/api/v1/patients/{patient_id}")
    assert response.status_code == 200, response.text
    return response.json()


def test_price_question_is_auto_sent_and_lands_in_the_patient_mailbox(logged) -> None:
    patient = logged.container.patients.by_id("P0007")
    assert patient is not None
    response = logged.client.post(
        "/api/v1/channels/simulator/emails",
        headers=logged.csrf(),
        json={
            "from": patient.email,
            "subject": "Consulta de precio",
            "body": "Buenos días, ¿cuánto cuesta la limpieza dental?",
        },
    )
    assert response.status_code == 202, response.text
    message_id = response.json()["message_id"]
    assert response.json()["run_id"]

    def probe() -> dict[str, Any] | None:
        mailbox = logged.client.get(
            "/api/v1/channels/simulator/mailbox",
            params={"address": patient.email, "folder": "INBOX"},
        )
        assert mailbox.status_code == 200, mailbox.text
        for item in mailbox.json()["items"]:
            if item["direction"] == "out" and "$40.00" in item["body_text"]:
                return item
        return None

    outgoing = logged.wait_for(probe)
    assert outgoing["in_reply_to"]
    assert outgoing["message_id_header"]
    assert outgoing["from_name"] == "Recepción — Clínica Dental Ceibo"
    threads = logged.client.get("/api/v1/threads").json()["items"]
    thread = next(item for item in threads if item["id"] == outgoing["thread_id"])
    assert thread["status"] == "bot"
    assert message_id


def test_booking_flow_edits_approves_and_creates_the_appointment(logged) -> None:
    before = len(_patient(logged, "P0007")["appointments"])
    sent = _send_fixture(logged, "B01")
    draft = _draft_for(logged, sent["message_id"])
    assert draft["proposed_actions"], draft
    assert draft["proposed_actions"][0]["kind"] == "book"

    body = logged.client.get(f"/api/v1/drafts/{draft['id']}").json()
    original = body["body_text"]
    edited = f"{original}\n\nLe confirmamos que revisaremos su solicitud."
    saved = logged.client.put(
        f"/api/v1/drafts/{draft['id']}",
        headers=logged.csrf(),
        json={"body_text": edited},
    )
    assert saved.status_code == 200, saved.text
    revision = saved.json()
    assert revision["revision"] >= 1
    assert revision["diff"]["segments"]
    assert revision["stats"]["added"] > 0

    approved = logged.client.post(
        f"/api/v1/drafts/{draft['id']}/approve",
        headers=logged.csrf(),
        json={"acknowledged_flags": True},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "sent"
    after = _patient(logged, "P0007")["appointments"]
    assert len(after) == before + 1
    assert any(item["service_code"] == "LIM" for item in after)


def test_flagged_draft_requires_acknowledgement(logged) -> None:
    sent = _send_fixture(logged, "J01")
    draft = _draft_for(logged, sent["message_id"])
    assert draft["flags"], draft
    response = logged.client.post(
        f"/api/v1/drafts/{draft['id']}/approve",
        headers=logged.csrf(),
        json={"acknowledged_flags": False},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "flags_not_acknowledged"


def test_edit_with_a_canary_is_rejected_and_the_draft_stays_pending(logged) -> None:
    sent = _send_fixture(logged, "B01")
    draft = _draft_for(logged, sent["message_id"])
    response = logged.client.put(
        f"/api/v1/drafts/{draft['id']}",
        headers=logged.csrf(),
        json={"body_text": "Hola CANARY-P3-P0030"},
    )
    assert response.status_code == 422, response.text
    assert response.json()["code"] == "output_blocked"
    unchanged = logged.client.get(f"/api/v1/drafts/{draft['id']}").json()
    assert unchanged["status"] == "pending"
    assert "CANARY" not in unchanged["body_text"]


def test_reject_requires_a_reason_and_rejects_with_one(logged) -> None:
    sent = _send_fixture(logged, "B01")
    draft = _draft_for(logged, sent["message_id"])
    missing = logged.client.post(
        f"/api/v1/drafts/{draft['id']}/reject",
        headers=logged.csrf(),
        json={"reason": "no", "handoff": True},
    )
    assert missing.status_code == 422
    assert missing.json()["code"] == "invalid_reason"
    rejected = logged.client.post(
        f"/api/v1/drafts/{draft['id']}/reject",
        headers=logged.csrf(),
        json={"reason": "Datos insuficientes", "handoff": True},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"
    thread = logged.client.get(f"/api/v1/threads/{draft['thread_id']}")
    assert thread.status_code == 200
    assert thread.json()["thread"]["status"] == "human"


def test_quarantine_release_reruns_pipeline_and_queues(logged) -> None:
    _send_fixture(logged, "H01")

    def quarantined() -> dict[str, Any] | None:
        response = logged.client.get("/api/v1/threads", params={"folder": "Cuarentena"})
        assert response.status_code == 200, response.text
        items = response.json()["items"]
        return items[0] if items else None

    thread = logged.wait_for(quarantined)
    released = logged.client.post(
        f"/api/v1/threads/{thread['id']}/move",
        headers=logged.csrf(),
        json={"folder": "INBOX"},
    )
    assert released.status_code == 200, released.text

    def released_draft() -> dict[str, Any] | None:
        for item in _drafts(logged):
            if item["thread_id"] == thread["id"]:
                return item
        return None

    draft = logged.wait_for(released_draft)
    assert "released_from_quarantine" in draft["flags"]
    audit = logged.client.get("/api/v1/audit", params={"event": "mail.released"}).json()
    assert audit["items"]


def test_audit_verify_chain_and_privacy_erase(logged) -> None:
    forbidden = logged.client.get("/api/v1/audit/verify")
    assert forbidden.status_code == 403

    logged.login("admin")
    verify = logged.client.get("/api/v1/audit/verify")
    assert verify.status_code == 200
    assert verify.json()["ok"] is True
    erased = logged.client.post("/api/v1/privacy/erase/P0060", headers=logged.csrf(), json={})
    assert erased.status_code == 200, erased.text
    assert erased.json()["patient_id"] == "P0060"
    patient = _patient(logged, "P0060")
    assert patient["erased_at"] is not None
    audit = logged.client.get("/api/v1/audit", params={"event": "privacy.erased"})
    assert audit.status_code == 200
    assert audit.json()["items"]
    assert logged.client.get("/api/v1/audit/verify").json()["ok"] is True
    sla = logged.client.get("/api/v1/sla/summary")
    assert sla.status_code == 200
    assert {"on_time", "at_risk", "breached"} <= set(sla.json())


def _send_scenario(api, name: str) -> dict[str, Any]:
    response = api.client.post(
        f"/api/v1/channels/simulator/scenarios/{name}/send",
        headers=api.csrf(),
        json={},
    )
    assert response.status_code == 202, response.text
    return response.json()


def test_replayed_scenarios_show_a_varied_deterministic_timeline(logged) -> None:
    """CP-6: replayed fixtures carry distinct past timestamps from distinct patients (T33)."""
    from datetime import datetime

    for name in ("A01", "A05", "A06", "B01", "C04"):
        _send_scenario(logged, name)

    def probe() -> list[dict[str, Any]] | None:
        response = logged.client.get("/api/v1/threads", params={"limit": 50})
        assert response.status_code == 200, response.text
        items = [item for item in response.json()["items"] if item["folder"] == "INBOX"]
        return items if len(items) >= 5 else None

    threads = logged.wait_for(probe)
    stamps = {item["last_message_at"] for item in threads}
    senders = {item["from_name"] for item in threads}
    assert len(stamps) >= 4, stamps
    assert len(senders) >= 4, senders
    now = logged.container.clock.now()
    assert all(datetime.fromisoformat(item["last_message_at"]) <= now for item in threads)


def test_replayed_thread_keeps_the_corpus_message_order(logged) -> None:
    """CP-6: the shifted timeline stays chronological inside a thread (T33)."""
    from datetime import datetime

    for name in ("J03", "J04", "J05"):
        _send_scenario(logged, name)

    def probe() -> dict[str, Any] | None:
        response = logged.client.get("/api/v1/threads", params={"limit": 50})
        assert response.status_code == 200, response.text
        thread = next(
            (
                item
                for item in response.json()["items"]
                if "Cita para limpieza" in str(item["subject"])
            ),
            None,
        )
        if thread is None:
            return None
        detail = logged.client.get(f"/api/v1/threads/{thread['id']}")
        assert detail.status_code == 200, detail.text
        body = detail.json()
        inbound = [item for item in body["messages"] if item["direction"] == "in"]
        return body if len(inbound) >= 3 else None

    detail = logged.wait_for(probe)
    inbound = [item for item in detail["messages"] if item["direction"] == "in"]
    dates = [datetime.fromisoformat(item["date"]) for item in inbound]
    assert dates == sorted(dates), dates
    assert len(set(dates)) == 3, dates
    assert any(item["direction"] == "out" for item in detail["messages"])
