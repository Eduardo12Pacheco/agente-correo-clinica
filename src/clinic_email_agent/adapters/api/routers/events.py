"""Server-Sent Events endpoint with replay and heartbeat (S52, D35)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from typing import Any, cast

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from clinic_email_agent.adapters.api.deps import (
    COMMON_ROLES,
    get_bus,
    require_roles,
)
from clinic_email_agent.adapters.api.sse import EventBus, EventRecord, Subscription

router = APIRouter(tags=["events"])


def _frame(event: EventRecord) -> str:
    payload = json.dumps(event.data, ensure_ascii=False, separators=(",", ":"), default=str)
    return f"id: {event.id}\nevent: {event.type}\ndata: {payload}\n\n"


def _replay_from(request: Request) -> int:
    raw = request.headers.get("Last-Event-ID", "0").strip()
    try:
        return max(0, int(raw))
    except ValueError:
        return 0


async def _stream(
    request: Request,
    subscription: Subscription,
    *,
    heartbeat_s: float,
) -> AsyncIterator[str]:
    try:
        for replayed in subscription.replay_events:
            yield _frame(replayed)
        while True:
            if await request.is_disconnected():
                break
            get_next = cast(Callable[[float], EventRecord | None], subscription.get)
            event: EventRecord | None = await asyncio.to_thread(get_next, heartbeat_s)
            if event is None:
                yield ": ping\n\n"
                continue
            yield _frame(event)
    finally:
        subscription.close()


@router.get("/events")
def events(
    request: Request,
    bus: EventBus = Depends(get_bus),
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> StreamingResponse:
    """Live typed events; reconnect with ``Last-Event-ID`` for replay."""
    subscription = bus.open(_replay_from(request))
    heartbeat = float(getattr(request.app.state, "sse_heartbeat_s", 15.0))
    return StreamingResponse(
        _stream(request, subscription, heartbeat_s=heartbeat),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


__all__ = ["router"]
