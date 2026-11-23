#!/usr/bin/env python3
"""Render the three bundled KB PDFs from Markdown (T8, S62).

The PDFs are committed fixtures for the attachment parser and the operator
knowledge base.  ``reportlab`` runs with ``invariant=1`` so two builds are
byte-identical (the test asserts it).  Build tools only: reportlab is a dev
dependency and never imported by the product.

Usage: ``uv run python scripts/build_kb_pdfs.py``
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
KB_DIR = ROOT / "src" / "clinic_email_agent" / "sample_data" / "kb"
PDF_DIR = KB_DIR / "pdf"

PDF_SOURCES = {
    "lista-de-precios.pdf": "servicios-y-precios.md",
    "guia-de-seguros.pdf": "seguros-y-pagos.md",
    "cuidados-post-extraccion.pdf": "cuidados-post-extraccion.md",
}

_PAGE_WIDTH, _PAGE_HEIGHT = A4
_LEFT = 54.0
_TOP = _PAGE_HEIGHT - 60.0
_BOTTOM = 60.0
_LINE_HEIGHT = 14.0
_WRAP_LIMIT = 86


def _front_matter(lines: list[str]) -> tuple[dict[str, str], list[str]]:
    if not lines or lines[0].strip() != "---":
        return {}, lines
    meta: dict[str, str] = {}
    index = 1
    while index < len(lines) and lines[index].strip() != "---":
        key, _, value = lines[index].partition(":")
        if key.strip():
            meta[key.strip()] = value.strip()
        index += 1
    return meta, lines[index + 1 :]


def _wrap(text: str, limit: int = _WRAP_LIMIT) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        if len(candidate) <= limit:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def render_pdf(markdown: str, output: Path) -> None:
    """Render one Markdown document to a deterministic PDF."""
    raw_lines = markdown.splitlines()
    meta, body_lines = _front_matter(raw_lines)
    output.parent.mkdir(parents=True, exist_ok=True)
    pdf = canvas.Canvas(str(output), pagesize=A4, invariant=1, pageCompression=0)
    y = _TOP

    def write(text: str, *, size: int = 10, leading: float = _LINE_HEIGHT) -> None:
        nonlocal y
        if y < _BOTTOM:
            pdf.showPage()
            pdf.setFont("Helvetica", size)
            y = _TOP
        pdf.setFont("Helvetica", size)
        pdf.drawString(_LEFT, y, text)
        y -= leading

    title = meta.get("title", output.stem)
    write(title, size=16, leading=22)
    y -= 4

    for line in body_lines:
        stripped = line.strip()
        if not stripped:
            y -= 6
            continue
        if stripped.startswith("# "):
            write(stripped[2:].strip(), size=13, leading=18)
            continue
        if stripped.startswith("## "):
            write(stripped[3:].strip(), size=12, leading=17)
            continue
        if stripped.startswith("### "):
            write(stripped[4:].strip(), size=11, leading=15)
            continue
        if re.fullmatch(r"-{3,}", stripped):
            y -= 4
            continue
        if stripped.startswith("|"):
            cells = [cell.strip() for cell in stripped.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells):
                continue
            stripped = " | ".join(cells)
        stripped = stripped.lstrip("-* ").strip() if stripped.startswith(("-", "*")) else stripped
        for chunk in _wrap(stripped):
            write(chunk)

    pdf.showPage()
    pdf.save()


def build_all(*, kb_dir: Path = KB_DIR, out_dir: Path = PDF_DIR) -> list[Path]:
    """Render every configured PDF and return the written paths."""
    written: list[Path] = []
    for pdf_name, source_name in PDF_SOURCES.items():
        markdown = (kb_dir / source_name).read_text(encoding="utf-8")
        target = out_dir / pdf_name
        render_pdf(markdown, target)
        written.append(target)
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kb-dir", type=Path, default=KB_DIR)
    parser.add_argument("--out", type=Path, default=PDF_DIR)
    args = parser.parse_args()
    for path in build_all(kb_dir=args.kb_dir, out_dir=args.out):
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
