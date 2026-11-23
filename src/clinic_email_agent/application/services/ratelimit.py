"""Rate limits over the persisted auto-send log (D27, D31)."""

from __future__ import annotations

import hashlib
import uuid
from datetime import timedelta

from pydantic import BaseModel, ConfigDict

from clinic_email_agent.application.ports.repositories import AutoSendLogRecord, AutoSendLogRepo
from clinic_email_agent.domain.clock import Clock


class RateLimitVerdict(BaseModel):
    """Outcome of a rate-limit check with a stable reason code."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    allowed: bool
    reason: str | None = None


class RateLimiter:
    """Counters backed by ``auto_send_log`` (S36/D27 limits)."""

    def __init__(
        self,
        repo: AutoSendLogRepo,
        clock: Clock,
        *,
        per_sender_24h: int = 3,
        per_hour_global: int = 30,
    ) -> None:
        self.repo = repo
        self._clock = clock
        self._per_sender = per_sender_24h
        self._per_hour = per_hour_global

    @staticmethod
    def hash_recipient(address: str) -> str:
        """Hash the recipient so the log never stores a raw address."""
        return hashlib.sha256(address.strip().lower().encode()).hexdigest()

    def check(self, recipient_hash: str, kind: str) -> RateLimitVerdict:
        now = self._clock.now()
        if (
            self.repo.count_since(recipient_hash, kind, now - timedelta(hours=24))
            >= self._per_sender
        ):
            return RateLimitVerdict(allowed=False, reason="rate_sender")
        if self.repo.count_since_any(kind, now - timedelta(hours=1)) >= self._per_hour:
            return RateLimitVerdict(allowed=False, reason="rate_global")
        return RateLimitVerdict(allowed=True)

    def record(
        self, recipient_hash: str, kind: str, *, ticket_id: str | None = None
    ) -> AutoSendLogRecord:
        entry = AutoSendLogRecord(
            id=str(uuid.uuid4()),
            ts=self._clock.now(),
            recipient_hash=recipient_hash,
            kind=kind,
            ticket_id=ticket_id,
        )
        self.repo.add(entry)
        return entry
