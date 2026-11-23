"""Chunker: front-matter, headings, size limit and PDF pages (D12, T11)."""

from __future__ import annotations

from pathlib import Path

import pytest

from clinic_email_agent.adapters.rag.chunker import (
    KbDocument,
    chunk_markdown,
    load_kb_documents,
    parse_front_matter,
)
from clinic_email_agent.domain.errors import ClassificationMismatch

SAMPLE = Path(__file__).resolve().parents[4] / "src" / "clinic_email_agent" / "sample_data"

DOC = """---
id: demo-doc
title: Documento de demostración
version: 2
updated: 2026-11-22
classification: public
---

# Documento de demostración

Texto introductorio.

## Horarios

Lunes a viernes de 08:00 a 19:00.

### Sábados

Sábados de 08:00 a 13:00.
"""


@pytest.mark.unit
def test_parse_front_matter_returns_typed_metadata() -> None:
    metadata, body = parse_front_matter(DOC)

    assert metadata["id"] == "demo-doc"
    assert metadata["version"] == 2
    assert metadata["classification"] == "public"
    assert body.lstrip().startswith("# Documento de demostración")


@pytest.mark.unit
def test_parse_front_matter_requires_the_opening_and_closing_fences() -> None:
    with pytest.raises(ValueError, match="front-matter"):
        parse_front_matter("# sin front matter\n")


@pytest.mark.unit
def test_chunk_markdown_splits_by_headings_and_prepends_heading() -> None:
    doc = chunk_markdown(DOC, doc_id="demo-doc", classification="public")

    assert doc.doc_id == "demo-doc"
    assert doc.title == "Documento de demostración"
    assert doc.version == 2
    assert doc.scope == "public"
    assert [chunk.chunk_id for chunk in doc.chunks] == ["demo-doc#0", "demo-doc#1", "demo-doc#2"]
    assert all(chunk.text.startswith(chunk.heading) for chunk in doc.chunks)
    assert any("Lunes a viernes" in chunk.text for chunk in doc.chunks)
    assert any("Sábados" in chunk.heading for chunk in doc.chunks)


@pytest.mark.unit
def test_every_chunk_respects_the_700_character_limit() -> None:
    long_paragraph = " ".join(f"palabra{index}" for index in range(400))
    text = (
        "---\nid: big\ntitle: Grande\nversion: 1\nupdated: 2026-11-22\n"
        "classification: public\n---\n\n# Grande\n\n## Sección\n\n"
        f"{long_paragraph}\n"
    )

    doc = chunk_markdown(text, doc_id="big", classification="public")

    assert len(doc.chunks) > 1
    assert all(len(chunk.text) <= 700 for chunk in doc.chunks)
    assert all(chunk.text.startswith(chunk.heading) for chunk in doc.chunks)


@pytest.mark.unit
def test_chunk_ordinals_are_contiguous_per_document() -> None:
    doc = chunk_markdown(DOC, doc_id="demo-doc", classification="public")
    assert [chunk.ord for chunk in doc.chunks] == list(range(len(doc.chunks)))


@pytest.mark.unit
def test_internal_classification_maps_to_the_internal_scope() -> None:
    internal = DOC.replace("classification: public", "classification: internal")
    doc = chunk_markdown(internal, doc_id="demo-doc", classification="internal")
    assert doc.scope == "internal"
    assert all(chunk.scope == "internal" for chunk in doc.chunks)


@pytest.mark.unit
def test_mismatched_classification_is_rejected() -> None:
    with pytest.raises(ClassificationMismatch):
        chunk_markdown(DOC, doc_id="demo-doc", classification="internal")


@pytest.mark.unit
def test_load_kb_documents_includes_public_pdfs_and_the_internal_protocol() -> None:
    documents = load_kb_documents(SAMPLE)

    public = [doc for doc in documents if doc.scope == "public"]
    internal = [doc for doc in documents if doc.scope == "internal"]
    assert len(public) == 18  # 15 Markdown docs + 3 PDFs
    assert len(internal) == 1
    assert internal[0].doc_id == "protocolo-recepcion"
    assert any(doc.doc_id == "lista-de-precios" for doc in public)
    assert any("$40.00" in chunk.text for doc in public for chunk in doc.chunks)
    for document in documents:
        assert isinstance(document, KbDocument)
        assert document.sha256
        assert document.chunks
        assert all(len(chunk.text) <= 700 for chunk in document.chunks)


@pytest.mark.unit
def test_loading_the_same_document_twice_keeps_the_same_sha256() -> None:
    first = {doc.doc_id: doc.sha256 for doc in load_kb_documents(SAMPLE)}
    second = {doc.doc_id: doc.sha256 for doc in load_kb_documents(SAMPLE)}
    assert first == second


@pytest.mark.unit
def test_invalid_front_matter_values_are_rejected() -> None:
    with pytest.raises(ValueError, match="classification"):
        chunk_markdown(
            DOC.replace("classification: public", "classification: secreto"),
            doc_id="demo-doc",
        )
    with pytest.raises(ValueError, match="id and title"):
        chunk_markdown(
            DOC.replace("id: demo-doc\n", ""),
            doc_id="demo-doc",
        )
    with pytest.raises(ValueError, match="date"):
        chunk_markdown(
            DOC.replace("updated: 2026-11-22", "updated: not-a-date"),
            doc_id="demo-doc",
        )


@pytest.mark.unit
def test_empty_sections_are_not_chunked() -> None:
    text = (
        "---\nid: empty\ntitle: Vacío\nversion: 1\nupdated: 2026-11-22\n"
        "classification: public\n---\n\n# Vacío\n\n## Nada\n\n## Algo\n\nContenido.\n"
    )
    doc = chunk_markdown(text, doc_id="empty", classification="public")
    assert [chunk.heading for chunk in doc.chunks] == ["Algo"]


@pytest.mark.unit
def test_a_very_long_heading_still_produces_bounded_chunks() -> None:
    heading = "Sección " + " ".join(f"palabra{index}" for index in range(100))
    text = (
        "---\nid: long-heading\ntitle: Largo\nversion: 1\nupdated: 2026-11-22\n"
        "classification: public\n---\n\n"
        f"## {heading}\n\n{_paragraph()} \n"
    )
    doc = chunk_markdown(text, doc_id="long-heading", classification="public")
    assert doc.chunks
    assert all(len(chunk.text) <= 700 for chunk in doc.chunks)


def _paragraph() -> str:
    return " ".join(f"detalle{index}" for index in range(200))


@pytest.mark.unit
def test_empty_pdf_directory_yields_no_pdf_documents(tmp_path: Path) -> None:
    (tmp_path / "kb" / "pdf").mkdir(parents=True)
    (tmp_path / "kb-internal").mkdir()
    assert load_kb_documents(tmp_path) == []
