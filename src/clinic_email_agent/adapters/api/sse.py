"""In-process SSE event bus with a bounded replay ring (D35, S52).

Application services publish from worker threads; the SSE endpoint subscribes
from the event loop. Each published event gets a monotonic id, the last 500 are
kept so a reconnecting client can replay from ``Last-Event-ID``.
"""

from __future__ import annotations

import queue
import threading
from collections import deque
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class EventRecord:
    """One typed event delivered to SSE clients."""

    id: int
    type: str
    data: dict[str, Any]


@dataclass
class Subscription:
    """A live subscription plus the replay window captured at subscribe time."""

    _queue: queue.Queue[EventRecord] = field(default_factory=queue.Queue)
    _replay: list[EventRecord] = field(default_factory=list)
    _closed: bool = False

    @property
    def replay_events(self) -> list[EventRecord]:
        """Events missed before subscribing (``Last-Event-ID`` recovery)."""
        return list(self._replay)

    def get(self, timeout: float) -> EventRecord | None:
        """Block up to ``timeout`` seconds for the next live event."""
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def close(self) -> None:
        """Stop receiving events."""
        self._closed = True

    @property
    def closed(self) -> bool:
        """Whether the subscriber closed the stream."""
        return self._closed

    def _deliver(self, event: EventRecord) -> None:
        if not self._closed:
            self._queue.put_nowait(event)


class EventBus:
    """Fan-out bus with ordering, replay and a bounded ring (D35)."""

    def __init__(self, *, ring_size: int = 500) -> None:
        self._lock = threading.Lock()
        self._next_id = 0
        self._ring: deque[EventRecord] = deque(maxlen=ring_size)
        self._subscribers: list[Subscription] = []

    @property
    def last_event_id(self) -> int:
        """Highest published event id (0 when empty)."""
        with self._lock:
            return self._next_id

    def publish(self, type: str, data: Mapping[str, Any]) -> None:
        """Publish one event to the ring and every live subscriber."""
        with self._lock:
            self._next_id += 1
            event = EventRecord(id=self._next_id, type=type, data=dict(data))
            self._ring.append(event)
            subscribers = list(self._subscribers)
        for subscriber in subscribers:
            subscriber._deliver(event)

    def replay(self, last_event_id: int = 0) -> list[EventRecord]:
        """Return the ring events with id greater than ``last_event_id``."""
        with self._lock:
            return [event for event in self._ring if event.id > last_event_id]

    def open(self, last_event_id: int = 0) -> Subscription:
        """Subscribe atomically with the replay window (no gaps, no duplicates)."""
        with self._lock:
            subscription = Subscription(
                _replay=[event for event in self._ring if event.id > last_event_id]
            )
            self._subscribers.append(subscription)
        return subscription

    def subscribe(self, last_event_id: int = 0) -> Iterator[EventRecord]:
        """Yield the replay window, then live events until the generator closes."""
        subscription = self.open(last_event_id)
        try:
            yield from subscription.replay_events
            while True:
                event = subscription.get(timeout=1.0)
                if event is not None:
                    yield event
        finally:
            self.close(subscription)

    def close(self, subscription: Subscription) -> None:
        """Remove ``subscription`` from the fan-out list."""
        subscription.close()
        with self._lock:
            if subscription in self._subscribers:
                self._subscribers.remove(subscription)


__all__ = ["EventBus", "EventRecord", "Subscription"]
