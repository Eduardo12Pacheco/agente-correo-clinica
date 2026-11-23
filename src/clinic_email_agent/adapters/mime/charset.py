"""Charset decoding with the D16 fallback chain (S10).

Declared charset first, then UTF-8, windows-1252 and finally latin-1 with
replacement. Every fallback is reported so the operator sees a degraded parse.
"""

from __future__ import annotations

import codecs
import re
from email.header import decode_header, make_header

_FALLBACKS: tuple[str, ...] = ("utf-8", "windows-1252", "latin-1")


def _codec_name(value: str) -> str | None:
    try:
        return codecs.lookup(value).name
    except (LookupError, ValueError):
        return None


def decode_bytes(data: bytes, declared: str | None) -> tuple[str, list[str]]:
    """Decode ``data`` using the declared charset and a deterministic fallback."""
    warnings: list[str] = []
    declared_name = _codec_name(declared) if declared else None
    if declared and declared_name is None:
        warnings.append(f"charset_desconocido:{declared}")
    effective = declared_name or "utf-8"

    # A BOM is mandatory for these codecs; without it a byte stream of even
    # length decodes to garbage instead of failing, hiding the real charset.
    missing_bom = (
        declared_name is not None
        and declared_name.startswith(("utf-16", "utf-32"))
        and not data.startswith((b"\xff\xfe", b"\xfe\xff", b"\x00\x00\xfe\xff"))
    )
    if missing_bom:
        declared_name = None
        warnings.append("fallback:utf-8")

    candidates: list[tuple[str, str]] = []
    if declared_name is not None:
        candidates.append((declared or declared_name, declared_name))
    for fallback in _FALLBACKS:
        candidates.append((fallback, _codec_name(fallback) or fallback))
    seen: set[str] = set()
    for label, name in candidates:
        if name in seen:
            continue
        seen.add(name)
        try:
            text = data.decode(name)
        except (UnicodeDecodeError, LookupError):
            continue
        if name != effective:
            warnings.append(f"fallback:{label}")
        return text, warnings

    warnings.append("fallback:latin-1")
    return data.decode("latin-1", errors="replace"), warnings


def decode_header_value(value: str) -> str:
    """Decode an RFC 2047 header value, never raising on broken encodings."""
    if not value:
        return ""
    try:
        decoded_value = str(make_header(decode_header(value)))
        return re.sub(r"\s+", " ", decoded_value).strip()
    except (LookupError, UnicodeDecodeError, ValueError):
        decoded: list[str] = []
        for part, charset in decode_header(value):
            if isinstance(part, bytes):
                text, _ = decode_bytes(part, charset)
                decoded.append(text)
            else:
                decoded.append(part)
        return re.sub(r"\s+", " ", " ".join(decoded)).strip()
