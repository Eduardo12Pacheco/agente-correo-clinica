"""PII and secret redaction for logs, traces and operator-visible payloads (D48)."""

from __future__ import annotations

import re

from clinic_email_agent.domain.cedula import mask_cedula

_CEDULA_RE = re.compile(r"(?<!\d)(\d{10})(?!\d)")
_EMAIL_RE = re.compile(r"(?<![\w.+-])([\w.+-]+)@([\w-]+(?:\.[\w-]+)+)")
_PHONE_RE = re.compile(
    r"""
    (?<!\d)
    (?:
        \+\d{1,3}(?:[ .-]?\d){6,12}
        | \(\d{2,3}\)\s?\d{3}[ .-]?\d{4}
        | 0\d{1,2}[ .-]?\d{3,4}[ .-]?\d{4}
        | 09\d{7}
    )
    (?!\d)
    """,
    re.VERBOSE,
)
_SK_RE = re.compile(r"sk-[A-Za-z0-9_-]{16,}")
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_SECRET_KV_RE = re.compile(
    r"(?i)\b(password|passwd|token|secret|authorization|api[_-]?key)\b"
    r"(\s*[:=]\s*)(?!Bearer\b)\S+",
)


def mask_email(value: str) -> str:
    """Mask an email address keeping its first local-part character."""
    local, sep, domain = value.partition("@")
    if not sep or not domain:
        return "***"
    prefix = local[:1] if local else ""
    return f"{prefix}***@{domain}"


def mask_phone(value: str) -> str:
    """Mask a phone number keeping its last three digits."""
    digits = re.sub(r"\D", "", value)
    if not digits:
        return "***"
    return f"***{digits[-3:]}"


def redact_text(text: str) -> str:
    """Redact cédulas, emails, phones, API keys and bearer tokens in ``text``."""
    if not text:
        return text
    text = _SK_RE.sub("sk-***", text)
    text = _BEARER_RE.sub("Bearer ***", text)
    text = _SECRET_KV_RE.sub(lambda match: f"{match.group(1)}{match.group(2)}***", text)
    text = _EMAIL_RE.sub(lambda match: mask_email(match.group(0)), text)
    text = _PHONE_RE.sub(lambda match: mask_phone(match.group(0)), text)
    text = _CEDULA_RE.sub(lambda match: mask_cedula(match.group(1)), text)
    return text
