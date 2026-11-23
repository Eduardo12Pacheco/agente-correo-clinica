"""Email parser port (S9, S1)."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from clinic_email_agent.domain.models import ParsedEmail


class EmailParserPort(Protocol):
    """Turn raw RFC 5322 bytes into a ``ParsedEmail``; never raises on garbage."""

    def parse(self, raw: bytes, *, received_at: datetime) -> ParsedEmail: ...
