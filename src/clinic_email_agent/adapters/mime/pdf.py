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


def extract_pdf_pages(
    data: bytes,
    *,
    max_pages: int = 20,
    max_chars: int = 20_000,
) -> tuple[list[str], str | None]:
    """Extract per-page text, honouring the page and character limits."""
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted:
            return [], _NOTE_ENCRYPTED
        pages = list(reader.pages)
    except (PyPdfError, ValueError, OSError, KeyError, TypeError):
        return [], _NOTE_UNREADABLE

    truncated_pages = len(pages) > max_pages
    extracted: list[str] = []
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
                extracted.append(text[:remaining])
                total = max_chars
                break
            extracted.append(text)
            total += len(text)
    except (PyPdfError, ValueError, KeyError, TypeError):
        return [], _NOTE_UNREADABLE

    note: str | None = None
    if truncated_pages:
        note = f"PDF truncado a {max_pages} páginas"
    elif total >= max_chars:
        note = f"PDF truncado a {max_chars} caracteres"
    return extracted, note


def extract_pdf(
    data: bytes,
    *,
    max_pages: int = 20,
    max_chars: int = 20_000,
) -> PdfResult:
    """Extract up to ``max_pages`` pages / ``max_chars`` characters from a PDF."""
    pages, note = extract_pdf_pages(data, max_pages=max_pages, max_chars=max_chars)
    text = "\n".join(pages)
    if len(text) > max_chars:
        text = text[:max_chars]
    return PdfResult(text=text, note=note)


__all__ = ["PdfResult", "extract_pdf", "extract_pdf_pages"]
