"""JSON-only LangGraph state (D8, S40).

Every value is a JSON scalar, list or dict. Domain objects are stored with
``model_dump(mode="json")`` and rebuilt inside nodes.
"""

from __future__ import annotations

from typing import Any, TypedDict


class MailState(TypedDict, total=False):
    """Typed state of one email pipeline run."""

    run_id: str
    message_id: str
    account_id: str
    received_at: str
    settings: dict[str, Any]
    raw_sha256: str
    duplicate: bool
    sender_is_clinic: bool
    parsed: dict[str, Any]
    thread: dict[str, Any]
    ticket: dict[str, Any]
    security: dict[str, Any]
    risk_flags: list[str]
    language: str
    intent: dict[str, Any]
    entities: dict[str, Any]
    identity: dict[str, Any]
    nonce: str
    tool_calls: list[dict[str, Any]]
    facts: dict[str, Any]
    proposed_actions: list[dict[str, Any]]
    draft: dict[str, Any]
    draft_id: str | None
    policy: dict[str, Any]
    ack: dict[str, Any]
    approval: dict[str, Any] | None
    outcome: dict[str, Any]
    steps: list[str]
    errors: list[dict[str, Any]]


__all__ = ["MailState"]
