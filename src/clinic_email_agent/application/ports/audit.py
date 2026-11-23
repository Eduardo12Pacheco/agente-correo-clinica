"""Append-only, hash-chained audit port (D34, S46)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field


class AuditRow(BaseModel):
    """One immutable audit event."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    seq: int
    ts: datetime
    actor: str
    event: str
    subject_type: str
    subject_id: str
    payload: dict[str, Any] = Field(default_factory=dict)
    prev_hash: str
    hash: str


class ChainStatus(BaseModel):
    """Result of verifying the audit chain."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ok: bool
    events: int
    broken_at: int | None = None
    detail: str = ""


class AuditPort(Protocol):
    """Storage contract for the hash-chained audit log."""

    def append(  # noqa: PLR0913 - explicit audit event API
        self,
        actor: str,
        event: str,
        subject_type: str,
        subject_id: str,
        payload: dict[str, Any],
        *,
        ts: datetime,
    ) -> AuditRow: ...

    def verify(self) -> ChainStatus: ...

    def tail(self, limit: int = 50) -> list[AuditRow]: ...
