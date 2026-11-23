"""Shared helpers for the SQLAlchemy repositories."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any


def as_date(value: date) -> date:
    return value


def like_pattern(query: str) -> str:
    """Build a safe ``LIKE`` pattern for a free-text search."""
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def json_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    return []


def json_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    return {}


def require_aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("repository datetimes must be timezone-aware")
    return value
