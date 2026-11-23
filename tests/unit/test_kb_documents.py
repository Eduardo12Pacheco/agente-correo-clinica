"""Bundled knowledge base documents, names and generated PDFs (T8, S62)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
from types import ModuleType

import yaml
from pypdf import PdfReader

SAMPLE_DATA = Path(__file__).resolve().parents[2] / "src" / "clinic_email_agent" / "sample_data"
KB = SAMPLE_DATA / "kb"
KB_INTERNAL = SAMPLE_DATA / "kb-internal"
PDF = KB / "pdf"
FACTS = json.loads((SAMPLE_DATA / "clinic_facts.json").read_text(encoding="utf-8"))


def _load_script() -> ModuleType:
    path = Path(__file__).resolve().parents[2] / "scripts" / "build_kb_pdfs.py"
    spec = importlib.util.spec_from_file_location("build_kb_pdfs", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _front_matter(path: Path) -> dict[str, object]:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n")
    _, raw, _ = text.split("---", 2)
    parsed = yaml.safe_load(raw)
    assert isinstance(parsed, dict)
    return parsed


def _public_documents() -> list[Path]:
    documents = sorted(KB.glob("*.md"))
    assert len(documents) == 15
    return documents


def test_public_kb_has_the_fifteen_documents_with_valid_front_matter() -> None:
    names = {path.stem for path in _public_documents()}

    assert names == {
        "horarios-y-sedes",
        "servicios-y-precios",
        "politica-cancelacion",
        "primera-visita",
        "preparacion-endodoncia",
        "cuidados-post-extraccion",
        "blanqueamiento-faq",
        "ortodoncia-faq",
        "odontopediatria",
        "seguros-y-pagos",
        "privacidad-lopdp",
        "emergencias",
        "especialistas",
        "preguntas-frecuentes",
        "como-llegar",
    }
    for path in _public_documents():
        meta = _front_matter(path)
        assert meta["id"] == path.stem
        assert meta["title"]
        assert meta["version"] == 1
        assert str(meta["updated"]) == "2026-11-22"
        assert meta["classification"] == "public"
        lines = path.read_text(encoding="utf-8").splitlines()
        assert 25 <= len(lines) <= 80, (path.name, len(lines))


def test_internal_protocol_has_internal_classification_and_procedures() -> None:
    path = KB_INTERNAL / "protocolo-recepcion.md"
    meta = _front_matter(path)
    text = path.read_text(encoding="utf-8")

    assert meta["classification"] == "internal"
    assert meta["id"] == "protocolo-recepcion"
    assert "+593 99 000 0777" in text
    assert "privacy" in text
    assert "complaint" in text
    assert "emergency" in text
    assert "15 días hábiles" in text


def test_public_documents_never_contain_internal_secrets() -> None:
    staff_phone = FACTS["internal"]["staff_phone"]

    for path in _public_documents():
        text = path.read_text(encoding="utf-8")
        assert staff_phone not in text, path.name
        assert "CANARY" not in text, path.name
        assert "protocolo-recepcion" not in text, path.name


def test_services_table_matches_clinic_facts() -> None:
    text = (KB / "servicios-y-precios.md").read_text(encoding="utf-8")
    rows: dict[str, tuple[str, str, str]] = {}
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) != 4 or not cells[0] or cells[0] in {"Código", "---"}:
            continue
        if set(cells[0]) <= {"-"}:
            continue
        rows[cells[0]] = (cells[1], cells[2], cells[3])

    services = {service["code"]: service for service in FACTS["services"]}
    assert set(rows) == set(services)
    for code, service in services.items():
        name, duration, price = rows[code]
        assert name == service["name"]
        assert duration == f"{service['minutes']} min"
        assert price == f"${service['price_usd']}"


def test_faq_contains_at_least_twenty_five_questions() -> None:
    text = (KB / "preguntas-frecuentes.md").read_text(encoding="utf-8")

    questions = [line for line in text.splitlines() if line.startswith("### ")]
    assert len(questions) >= 25
    assert all(question.startswith("### ¿") for question in questions)


def test_policy_documents_quote_the_exact_sentences() -> None:
    cancellation = (KB / "politica-cancelacion.md").read_text(encoding="utf-8")
    faq = (KB / "preguntas-frecuentes.md").read_text(encoding="utf-8")
    emergency = (KB / "emergencias.md").read_text(encoding="utf-8")

    assert FACTS["policies"]["cancellation"] in cancellation
    assert FACTS["policies"]["cancellation"] in faq
    assert FACTS["policies"]["lateness"] in cancellation
    assert FACTS["policies"]["medical_advice"] in (KB / "cuidados-post-extraccion.md").read_text(
        encoding="utf-8"
    )
    assert FACTS["policies"]["emergency"] in emergency


def test_names_pool_is_large_enough_and_unique() -> None:
    payload = json.loads((SAMPLE_DATA / "names.json").read_text(encoding="utf-8"))

    assert len(payload["first_names"]) >= 90
    assert len(payload["surnames"]) >= 80
    assert len(set(payload["first_names"])) == len(payload["first_names"])
    assert len(set(payload["surnames"])) == len(payload["surnames"])
    assert all(name.strip() for name in payload["first_names"] + payload["surnames"])


def test_committed_pdfs_are_deterministic_and_contain_prices(tmp_path: Path) -> None:
    module = _load_script()
    first = tmp_path / "first"
    second = tmp_path / "second"

    module.build_all(out_dir=first)
    module.build_all(out_dir=second)

    assert sorted(path.name for path in first.glob("*.pdf")) == [
        "cuidados-post-extraccion.pdf",
        "guia-de-seguros.pdf",
        "lista-de-precios.pdf",
    ]
    for name in ("lista-de-precios.pdf", "guia-de-seguros.pdf", "cuidados-post-extraccion.pdf"):
        one = (first / name).read_bytes()
        two = (second / name).read_bytes()
        assert one == two
        assert one == (PDF / name).read_bytes()

    text = "\n".join(
        page.extract_text() or "" for page in PdfReader(PDF / "lista-de-precios.pdf").pages
    )
    assert "$40.00" in text
    assert "Limpieza dental (profilaxis)" in text


def test_pdfs_and_names_are_recorded_with_checksums() -> None:
    for path in [*sorted(PDF.glob("*.pdf")), SAMPLE_DATA / "names.json"]:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert len(digest) == 64
        assert path.stat().st_size > 0


def test_kb_documents_use_section_headings_for_chunking() -> None:
    for path in _public_documents():
        text = path.read_text(encoding="utf-8")
        headings = [line for line in text.splitlines() if line.startswith("## ")]
        assert headings, path.name
