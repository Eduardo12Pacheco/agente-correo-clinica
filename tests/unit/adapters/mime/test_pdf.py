"""PDF text extraction with page and character limits (D19, S13)."""

from __future__ import annotations

import io

import pytest
from pypdf import PdfWriter
from reportlab.pdfgen import canvas  # type: ignore[import-untyped]

from clinic_email_agent.adapters.mime.pdf import extract_pdf


def _pdf_bytes(lines: list[str], *, pages: int = 1) -> bytes:
    buffer = io.BytesIO()
    document = canvas.Canvas(buffer, invariant=1)
    for page in range(pages):
        document.drawString(72, 760, f"Página {page + 1}")
        for index, line in enumerate(lines):
            document.drawString(72, 730 - index * 18, line)
        document.showPage()
    document.save()
    return buffer.getvalue()


@pytest.mark.unit
def test_extracts_text_from_pdf() -> None:
    result = extract_pdf(_pdf_bytes(["Limpieza dental: $40.00", "Dura 45 minutos"]))
    assert "Limpieza dental: $40.00" in result.text
    assert result.note is None


@pytest.mark.unit
def test_encrypted_pdf_is_skipped_with_note() -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.encrypt("secreto")
    buffer = io.BytesIO()
    writer.write(buffer)
    result = extract_pdf(buffer.getvalue())
    assert result.text == ""
    assert result.note == "PDF cifrado omitido"


@pytest.mark.unit
def test_corrupt_pdf_is_unreadable_with_note() -> None:
    result = extract_pdf(b"%PDF-1.4 not really a pdf")
    assert result.text == ""
    assert result.note == "PDF ilegible"


@pytest.mark.unit
def test_pdf_truncated_to_max_pages() -> None:
    result = extract_pdf(_pdf_bytes(["Contenido"], pages=25), max_pages=20)
    assert "Página 20" in result.text
    assert "Página 21" not in result.text
    assert result.note is not None
    assert "20" in result.note


@pytest.mark.unit
def test_pdf_truncated_to_max_chars() -> None:
    long_line = "x" * 500
    result = extract_pdf(_pdf_bytes([long_line] * 60), max_chars=200)
    assert len(result.text) <= 200
    assert result.note is not None
    assert "20000" not in result.note


@pytest.mark.unit
def test_extracted_pdf_text_has_no_invisible_characters() -> None:
    result = extract_pdf(_pdf_bytes(["Limpieza dental"]))
    assert "\u200b" not in result.text
    assert "Limpieza" in result.text
