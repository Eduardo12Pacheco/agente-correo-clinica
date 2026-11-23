"""Audit hashing primitives and the application-level audit service (D34)."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any

from clinic_email_agent.application.ports.audit import AuditPort, AuditRow, ChainStatus
from clinic_email_agent.domain.clock import Clock

GENESIS_HASH = "0" * 64


def canonical_audit_json(payload: Mapping[str, Any]) -> str:
    """Canonical JSON used as the hash-chain input (sorted, compact, UTF-8)."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def audit_hash(prev_hash: str, canonical: str) -> str:
    """Return ``sha256(prev_hash + canonical_json(row))`` in hex."""
    return hashlib.sha256(f"{prev_hash}{canonical}".encode()).hexdigest()


def audit_row_payload(  # noqa: PLR0913 - canonical row builder
    *,
    seq: int,
    ts_iso: str,
    actor: str,
    event: str,
    subject_type: str,
    subject_id: str,
    payload: Mapping[str, Any],
) -> dict[str, Any]:
    """Build the canonical mapping that is hashed for one audit row."""
    return {
        "seq": seq,
        "ts": ts_iso,
        "actor": actor,
        "event": event,
        "subject_type": subject_type,
        "subject_id": subject_id,
        "payload": dict(payload),
    }


class AuditService:
    """Thin use-case layer that stamps events with the clinic clock."""

    def __init__(self, port: AuditPort, clock: Clock) -> None:
        self._port = port
        self._clock = clock

    def append(
        self,
        actor: str,
        event: str,
        subject_type: str,
        subject_id: str,
        payload: Mapping[str, Any] | None = None,
    ) -> AuditRow:
        return self._port.append(
            actor,
            event,
            subject_type,
            subject_id,
            dict(payload or {}),
            ts=self._clock.now(),
        )

    def verify(self) -> ChainStatus:
        return self._port.verify()

    def tail(self, limit: int = 50) -> list[AuditRow]:
        return self._port.tail(limit)
