"""Event bus unit tests and the live SSE server test (S52, D35)."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

import pytest
import uvicorn

from clinic_email_agent.adapters.api.sse import EventBus


def test_event_bus_orders_ids_and_replays_after_last_event_id() -> None:
    bus = EventBus(ring_size=500)
    for index in range(3):
        bus.publish("pipeline.step", {"index": index})
    events = list(bus.replay(0))
    assert [event.id for event in events] == [1, 2, 3]
    replay = list(bus.replay(1))
    assert [event.id for event in replay] == [2, 3]
    assert replay[0].type == "pipeline.step"
    assert replay[0].data == {"index": 1}


def test_event_bus_ring_keeps_only_the_last_500() -> None:
    bus = EventBus(ring_size=500)
    for index in range(510):
        bus.publish("pipeline.step", {"index": index})
    replay = list(bus.replay(0))
    assert len(replay) == 500
    assert replay[0].id == 11
    assert replay[-1].id == 510


def test_event_bus_publishes_to_live_subscribers() -> None:
    bus = EventBus()

    def consume() -> None:
        for event in bus.subscribe():
            received.append(event)
            if len(received) == 2:
                return

    received: list[object] = []
    thread = threading.Thread(target=consume)
    thread.start()
    time.sleep(0.05)
    bus.publish("mail.received", {"message_id": "m1"})
    bus.publish("pipeline.finished", {"outcome": "queue"})
    thread.join(timeout=2)
    assert [event.type for event in received] == ["mail.received", "pipeline.finished"]


def _wait_until(predicate: Callable[[], bool], *, timeout: float = 15.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError("condition not met")


@pytest.fixture
def live_server(app) -> str:
    config = uvicorn.Config(app, host="127.0.0.1", port=23091, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    _wait_until(lambda: server.started)
    try:
        yield "http://127.0.0.1:23091"
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        assert not thread.is_alive()


def test_live_sse_stream_receives_pipeline_events(
    live_server: str, http_login: Callable[..., object]
) -> None:
    import httpx

    client = http_login(live_server)  # type: ignore[operator]
    assert isinstance(client, httpx.Client)
    csrf = client.get("/api/v1/auth/me").json()["csrf_token"]
    received: list[str] = []
    heartbeat = {"seen": False}

    def post_mail() -> None:
        time.sleep(0.3)
        response = client.post(
            "/api/v1/channels/simulator/emails",
            headers={"X-CSRF-Token": csrf},
            json={
                "from": "paciente1@paciente.example",
                "subject": "Precio de una limpieza",
                "body": "¿Cuánto cuesta la limpieza dental?",
            },
        )
        assert response.status_code == 202, response.text

    poster = threading.Thread(target=post_mail)
    try:
        with client.stream("GET", "/api/v1/events") as stream:
            assert stream.status_code == 200
            assert stream.headers["content-type"].startswith("text/event-stream")
            # Subscribe before delivering so ``mail.received`` cannot be lost.
            poster.start()
            for line in stream.iter_lines():
                if line.startswith(": ping"):
                    heartbeat["seen"] = True
                elif line.startswith("event:"):
                    received.append(line.split(":", 1)[1].strip())
                if "pipeline.finished" in received and heartbeat["seen"]:
                    break
    finally:
        poster.join(timeout=10)
        client.close()
    assert "mail.received" in received
    assert "pipeline.step" in received
    assert "pipeline.finished" in received
    assert heartbeat["seen"], "expected a heartbeat comment on the SSE stream"
