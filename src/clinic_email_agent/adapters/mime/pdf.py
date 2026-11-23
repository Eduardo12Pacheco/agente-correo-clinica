"""PDF text extraction with page and character limits (D19, S13)."""

from __future__ import annotations

import io
from dataclasses import dataclass

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from clinic_email_agent.domain.security.injection import strip_zero_width

_NOTE_ENCRYPTED = "PDF cifrado omitido"
_NOTE_UNREADABLE = "PDF ilegible"


@dataclass(frozen=True)
class PdfResult:
    """Extracted, sanitised text plus an optional Spanish operator note."""

    text: str
    note: str | None = None


def extract_pdf(
    data: bytes,
    *,
    max_pages: int = 20,
    max_chars: int = 20_000,
) -> PdfResult:
    """Extract up to ``max_pages`` pages / ``max_chars`` characters from a PDF."""
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted:
            return PdfResult(text="", note=_NOTE_ENCRYPTED)
        pages = list(reader.pages)
    except (PyPdfError, ValueError, OSError, KeyError, TypeError):
        return PdfResult(text="", note=_NOTE_UNREADABLE)

    truncated_pages = len(pages) > max_pages
    chunks: list[str] = []
    total = 0
    try:
        for page in pages[:max_pages]:
            text = strip_zero_width(page.extract_text() or "")
            if not text:
                continue
            remaining = max_chars - total
            if remaining <= 0:
                break
            if len(text) > remaining:
                chunks.append(text[:remaining])
                total = max_chars
                break
            chunks.append(text)
            total += len(text)
    except (PyPdfError, ValueError, KeyError, TypeError):
        return PdfResult(text="", note=_NOTE_UNREADABLE)

    text = "\n".join(chunks)
    if len(text) > max_chars:
        text = text[:max_chars]
    note: str | None = None
    if truncated_pages:
        note = f"PDF truncado a {max_pages} páginas"
    elif len(text) >= max_chars:
        note = f"PDF truncado a {max_chars} caracteres"
    return PdfResult(text=text, note=note)
