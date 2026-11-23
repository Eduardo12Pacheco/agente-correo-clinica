"""Shared retry helper for the HTTP embedding adapters (D11)."""

from __future__ import annotations

import time

import httpx

from clinic_email_agent.domain.errors import LlmError
from clinic_email_agent.domain.policy.redaction import redact_text

_TIMEOUT_S = 120.0
_BATCH_SIZE = 16
_RETRY_DELAYS = (0.5, 1.0)
_SERVER_ERROR = 500


def batched(items: list[str], size: int = _BATCH_SIZE) -> list[list[str]]:
    """Split a list into batches of at most ``size`` items."""
    return [items[index : index + size] for index in range(0, len(items), size)]


def post_json(
    url: str,
    payload: dict[str, object],
    *,
    transport: httpx.BaseTransport | None,
    retry_delay: float | None = None,
) -> dict[str, object]:
    """POST JSON with two retries on connection errors and 5xx responses."""
    delays = _RETRY_DELAYS if retry_delay is None else (retry_delay, retry_delay)
    last_error: Exception | None = None
    with httpx.Client(timeout=_TIMEOUT_S, transport=transport) as client:
        for attempt in range(len(delays) + 1):
            try:
                response = client.post(url, json=payload)
                if response.status_code >= _SERVER_ERROR:
                    last_error = LlmError(
                        f"embedding provider returned HTTP {response.status_code}"
                    )
                else:
                    response.raise_for_status()
                    body = response.json()
                    if not isinstance(body, dict):
                        raise LlmError("embedding provider returned a non-object payload")
                    return body
            except (httpx.ConnectError, httpx.TimeoutException) as error:
                last_error = error
            except httpx.HTTPStatusError as error:
                detail = redact_text(error.response.text[:300]) or error.response.reason_phrase
                raise LlmError(f"embedding request failed: {detail}") from error
            if attempt < len(delays):
                time.sleep(delays[attempt])
    detail = redact_text(str(last_error)) if last_error is not None else "unknown error"
    raise LlmError(f"embedding request failed after retries: {detail}")


__all__ = ["batched", "post_json"]
