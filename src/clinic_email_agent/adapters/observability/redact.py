"""Redaction helpers shared by logs, traces and operator payloads (D48)."""

from __future__ import annotations

from typing import Any

from clinic_email_agent.domain.policy.redaction import redact_text

__all__ = ["redact_mapping", "redact_text"]


def redact_mapping(value: Any) -> Any:
    """Recursively redact every string in a mapping/list/tuple (copy-on-write)."""
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        return {key: redact_mapping(item) for key, item in value.items()}
    if isinstance(value, list):
        return [redact_mapping(item) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_mapping(item) for item in value)
    return value
