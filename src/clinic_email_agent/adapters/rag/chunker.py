"""Knowledge-base chunking: front matter, headings, size limit and PDF pages (D12).

Chunks are the unit of retrieval.  A Markdown document is split on ``##``/``###``
headings; each section is trimmed to at most :data:`MAX_CHUNK_CHARS` characters
(including its heading) by breaking on blank lines first and on words second.
PDF files are chunked page by page so every chunk carries its page heading.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from clinic_email_agent.adapters.mime.pdf import extract_pdf_pages
from clinic_email_agent.domain.errors import ClassificationMismatch

MAX_CHUNK_CHARS = 700
_MIN_HEADING_BUDGET = 80
_MIN_TABLE_CELL_CHARS = 40
_MIN_TABLE_ROWS = 2
_HEADING_RE = re.compile(r"^(##|###)\s+(.+?)\s*$")
_FENCE = "---"
_VALID_CLASSIFICATIONS = frozenset({"public", "internal"})


@dataclass(frozen=True)
class Chunk:
    """One retrievable fragment of a knowledge-base document."""

    chunk_id: str
    doc_id: str
    ord: int
    heading: str
    text: str
    scope: str


@dataclass(frozen=True)
class KbDocument:
    """A parsed knowledge-base document ready to be indexed."""

    doc_id: str
    title: str
    version: int
    updated: date
    classification: str
    scope: str
    sha256: str
    source: str
    chunks: tuple[Chunk, ...]


def parse_front_matter(text: str) -> tuple[dict[str, Any], str]:
    """Split a Markdown document into validated front matter and body."""
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != _FENCE:
        raise ValueError("knowledge document is missing its opening front-matter fence")
    closing: int | None = None
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == _FENCE:
            closing = index
            break
    if closing is None:
        raise ValueError("knowledge document is missing its closing front-matter fence")
    raw = "".join(lines[1:closing])
    metadata = yaml.safe_load(raw)
    if not isinstance(metadata, dict):
        raise ValueError("knowledge document front matter must be a mapping")
    if not metadata.get("id") or not metadata.get("title"):
        raise ValueError("knowledge document front matter needs id and title")
    classification = str(metadata.get("classification", ""))
    if classification not in _VALID_CLASSIFICATIONS:
        raise ValueError(f"invalid classification: {classification!r}")
    return dict(metadata), "".join(lines[closing + 1 :])


def _scope_for(classification: str) -> str:
    return "internal" if classification == "internal" else "public"


def _metadata_date(value: object) -> date:
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value)
    raise ValueError(f"invalid front-matter date: {value!r}")


def _clean_lines(lines: list[str]) -> str:
    stripped = [line.rstrip() for line in lines]
    while stripped and not stripped[0]:
        stripped.pop(0)
    while stripped and not stripped[-1]:
        stripped.pop()
    cleaned: list[str] = []
    for line in stripped:
        if not line and cleaned and not cleaned[-1]:
            continue
        cleaned.append(line)
    return "\n".join(cleaned).strip()


def _split_long_paragraph(paragraph: str, budget: int) -> list[str]:
    """Split an oversized paragraph on spaces, falling back to hard cuts."""
    if budget <= 0:
        budget = MAX_CHUNK_CHARS
    pieces: list[str] = []
    current = ""
    for word in paragraph.split():
        if len(word) > budget:
            if current:
                pieces.append(current)
                current = ""
            pieces.extend(word[index : index + budget] for index in range(0, len(word), budget))
            continue
        if not current:
            current = word
        elif len(current) + 1 + len(word) <= budget:
            current = f"{current} {word}"
        else:
            pieces.append(current)
            current = word
    if current:
        pieces.append(current)
    return pieces


def _is_table(paragraph: str) -> bool:
    lines = [line for line in paragraph.splitlines() if line.strip()]
    return len(lines) >= _MIN_TABLE_ROWS and all(line.lstrip().startswith("|") for line in lines)


def _split_table(paragraph: str, budget: int) -> list[str]:
    """Keep markdown tables compact by repeating the header every few rows."""
    lines = [line for line in paragraph.splitlines() if line.strip()]
    header = lines[:2]
    rows = lines[2:]
    if not rows:
        return [paragraph]
    header_text = "\n".join(header)
    max_rows = max(1, min(_MIN_TABLE_ROWS, (budget - len(header_text)) // _MIN_TABLE_CELL_CHARS))
    pieces: list[str] = []
    for index in range(0, len(rows), max_rows):
        pieces.append("\n".join([header_text, *rows[index : index + max_rows]]))
    return pieces


def _section_pieces(body: str, budget: int) -> list[str]:
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", body) if part.strip()]
    pieces: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if _is_table(paragraph):
            pieces.extend(_split_table(paragraph, budget))
            current = ""
            continue
        if len(paragraph) <= budget:
            if not current:
                current = paragraph
            elif len(current) + 2 + len(paragraph) <= budget:
                current = f"{current}\n\n{paragraph}"
            else:
                pieces.append(current)
                current = paragraph
            continue
        if current:
            pieces.append(current)
            current = ""
        pieces.extend(_split_long_paragraph(paragraph, budget))
    if current:
        pieces.append(current)
    return pieces


def _section_chunks(
    *,
    heading: str,
    body: str,
    doc_id: str,
    scope: str,
    ordinal: int,
) -> tuple[list[Chunk], int]:
    text_body = _clean_lines(body.splitlines())
    if not text_body:
        return [], ordinal
    clean_heading = heading.strip() or doc_id
    budget = MAX_CHUNK_CHARS - len(clean_heading) - 2
    if budget < _MIN_HEADING_BUDGET:
        clean_heading = clean_heading[: MAX_CHUNK_CHARS - 100].rstrip()
        budget = MAX_CHUNK_CHARS - len(clean_heading) - 2
    chunks: list[Chunk] = []
    for piece in _section_pieces(text_body, budget):
        text = f"{clean_heading}\n\n{piece}".strip()
        if len(text) > MAX_CHUNK_CHARS:
            text = text[:MAX_CHUNK_CHARS]
        chunks.append(
            Chunk(
                chunk_id=f"{doc_id}#{ordinal}",
                doc_id=doc_id,
                ord=ordinal,
                heading=clean_heading,
                text=text,
                scope=scope,
            )
        )
        ordinal += 1
    return chunks, ordinal


def chunk_markdown(
    text: str,
    *,
    doc_id: str,
    classification: str | None = None,
) -> KbDocument:
    """Split a Markdown document into deterministic, heading-aware chunks."""
    metadata, body = parse_front_matter(text)
    declared = str(metadata["classification"])
    if classification is not None and classification != declared:
        raise ClassificationMismatch(f"document {doc_id!r} is {declared!r}, not {classification!r}")
    scope = _scope_for(declared)
    title = str(metadata["title"])
    version = int(metadata.get("version", 1))
    updated = _metadata_date(metadata.get("updated"))

    chunks: list[Chunk] = []
    ordinal = 0
    heading = title
    parent = ""
    buffer: list[str] = []

    def flush() -> None:
        nonlocal ordinal
        produced, ordinal = _section_chunks(
            heading=heading,
            body="\n".join(buffer),
            doc_id=doc_id,
            scope=scope,
            ordinal=ordinal,
        )
        chunks.extend(produced)

    for line in body.splitlines():
        if re.match(r"^#\s+", line) and not re.match(r"^##", line):
            continue
        match = _HEADING_RE.match(line)
        if match is None:
            buffer.append(line)
            continue
        flush()
        buffer = []
        level, raw_heading = match.groups()
        if level == "##":
            parent = raw_heading.strip()
            heading = parent
        else:
            heading = f"{parent} — {raw_heading.strip()}" if parent else raw_heading.strip()
    flush()

    return KbDocument(
        doc_id=doc_id,
        title=title,
        version=version,
        updated=updated,
        classification=declared,
        scope=scope,
        sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        source=str(metadata.get("id", doc_id)),
        chunks=tuple(chunks),
    )


def _pdf_document(path: Path, doc_id: str) -> KbDocument | None:
    data = path.read_bytes()
    pages, _note = extract_pdf_pages(data)
    if not pages:
        return None
    title = doc_id.replace("-", " ").capitalize()
    chunks: list[Chunk] = []
    ordinal = 0
    for page_number, page_text in enumerate(pages, start=1):
        produced, ordinal = _section_chunks(
            heading=f"{title} — página {page_number}",
            body=page_text,
            doc_id=doc_id,
            scope="public",
            ordinal=ordinal,
        )
        chunks.extend(produced)
    if not chunks:
        return None
    return KbDocument(
        doc_id=doc_id,
        title=title,
        version=1,
        updated=date(2026, 11, 22),
        classification="public",
        scope="public",
        sha256=hashlib.sha256(data).hexdigest(),
        source=path.name,
        chunks=tuple(chunks),
    )


def _sample_data_root() -> Path:
    # In a source checkout and inside a PyInstaller bundle the data lives next to
    # the package itself; resources.files() is the fallback for unusual loaders.
    candidate = Path(__file__).resolve().parents[2] / "sample_data"
    if candidate.is_dir():
        return candidate
    from importlib import resources  # noqa: PLC0415 - only needed for the bundled root

    return Path(str(resources.files("clinic_email_agent.sample_data")))


def load_kb_documents(root: Path | None = None) -> list[KbDocument]:
    """Load the bundled Markdown documents, PDFs and internal protocol."""
    base = root if root is not None else _sample_data_root()
    documents: list[KbDocument] = []
    for path in sorted((base / "kb").glob("*.md")):
        documents.append(
            chunk_markdown(
                path.read_text(encoding="utf-8"),
                doc_id=path.stem,
                classification="public",
            )
        )
    used_ids = {document.doc_id for document in documents}
    for path in sorted((base / "kb" / "pdf").glob("*.pdf")):
        doc_id = path.stem if path.stem not in used_ids else f"{path.stem}-pdf"
        document = _pdf_document(path, doc_id)
        if document is not None:
            used_ids.add(document.doc_id)
            documents.append(document)
    for path in sorted((base / "kb-internal").glob("*.md")):
        documents.append(
            chunk_markdown(
                path.read_text(encoding="utf-8"),
                doc_id=path.stem,
                classification="internal",
            )
        )
    return documents


__all__ = [
    "MAX_CHUNK_CHARS",
    "Chunk",
    "KbDocument",
    "chunk_markdown",
    "load_kb_documents",
    "parse_front_matter",
]
