"""``docs/THIRD_PARTY.md`` is generated, licensed and checksum-tested (T22, S74)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from typer.testing import CliRunner

from clinic_email_agent.adapters.cli.main import app
from clinic_email_agent.application.docs_third_party import (
    CHECKSUMS_BEGIN,
    CHECKSUMS_END,
    PYTHON_SNAPSHOT,
    UI_SNAPSHOT,
    checksum_rows,
    render_third_party_doc,
)

REPO = Path(__file__).resolve().parents[2]


def test_committed_third_party_document_is_up_to_date() -> None:
    rendered = render_third_party_doc(REPO)
    committed = (REPO / "docs" / "THIRD_PARTY.md").read_text(encoding="utf-8")

    assert committed == rendered
    assert "<!-- BEGIN CHECKSUMS -->" in committed
    assert "GreenMail" in committed
    assert "qwen2.5:7b-instruct" in committed
    assert "bge-m3" in committed
    assert "Inter" in committed
    assert "PyInstaller" in committed


def test_checksums_cover_every_sample_data_and_corpus_file() -> None:
    rows = checksum_rows(REPO)
    paths = {row["path"] for row in rows}

    sample_files = {
        path.relative_to(REPO).as_posix()
        for path in (REPO / "src" / "clinic_email_agent" / "sample_data").rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }
    corpus_files = {
        path.relative_to(REPO).as_posix()
        for path in (REPO / "corpus").rglob("*")
        if path.is_file() and path.name != ".gitkeep"
    }
    assert sample_files <= paths
    assert corpus_files <= paths
    assert CHECKSUMS_BEGIN == "<!-- BEGIN CHECKSUMS -->"
    assert CHECKSUMS_END == "<!-- END CHECKSUMS -->"

    digest = hashlib.sha256((REPO / "corpus" / "labels.yaml").read_bytes()).hexdigest()
    assert any(row["path"] == "corpus/labels.yaml" and row["sha256"] == digest for row in rows)


def test_license_snapshots_are_sorted_json_without_absolute_paths() -> None:
    for name in (UI_SNAPSHOT, PYTHON_SNAPSHOT):
        snapshot = json.loads((REPO / "docs" / "assets" / name).read_text(encoding="utf-8"))
        assert snapshot["schema"] in {
            "clinic-mail.ui-licenses/v1",
            "clinic-mail.python-licenses/v1",
        }
        names = [package["name"] for package in snapshot["packages"]]
        assert names == sorted(names)
        raw = json.dumps(snapshot)
        assert "/home/" not in raw
        assert "/Users/" not in raw
        assert all(package["license"] for package in snapshot["packages"])


def test_docs_third_party_check_mode_is_green_and_never_needs_pnpm() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["docs", "third-party", "--check"])

    assert result.exit_code == 0, result.output
    assert "up to date" in result.output


def test_every_required_license_is_listed_for_the_bundled_assets() -> None:
    document = (REPO / "docs" / "THIRD_PARTY.md").read_text(encoding="utf-8")

    for expected in ("MIT", "BSD-3-Clause", "Apache-2.0", "OFL-1.1", "ISC"):
        assert expected in document
    for expected in (
        "Python",
        "sqlite-vec",
        "GreenMail",
        "Ollama",
        "Informe de evaluación",
        "SHA-256",
    ):
        assert expected in document
