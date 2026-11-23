"""Reproducibility of the corpus artefacts (S63, D44)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from typer.testing import CliRunner

from clinic_email_agent.adapters.cli.commands.corpus import corpus_app
from clinic_email_agent.corpus.builder import (
    build_all,
    build_email,
    render_labels,
    render_manifest,
    write_corpus,
)
from clinic_email_agent.corpus.specs_core import all_specs

runner = CliRunner()


def _read_tree(root: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_build_twice_in_different_directories_is_byte_identical(tmp_path: Path) -> None:
    first = tmp_path / "one"
    second = tmp_path / "two"
    assert write_corpus(first) == 94
    assert write_corpus(second) == 94
    assert _read_tree(first) == _read_tree(second)
    assert len(list((first / "eml").glob("*.eml"))) == 94
    total = sum(len(payload) for payload in _read_tree(first).values())
    assert total <= 1_500 * 1024


def test_manifest_lists_every_email_and_labels() -> None:
    labels = render_labels()
    manifest = render_manifest(build_all(), labels).decode("utf-8").splitlines()
    assert len(manifest) == 95
    assert manifest[-1] == f"{hashlib.sha256(labels).hexdigest()}  labels.yaml"
    assert manifest[0].endswith("  eml/A01.eml")
    assert manifest[93].endswith("  eml/L03.eml")
    expected = hashlib.sha256(build_email(all_specs()[0])).hexdigest()
    assert manifest[0].startswith(expected)


def test_verify_round_trip(tmp_path: Path) -> None:
    write_corpus(tmp_path)
    result = runner.invoke(corpus_app, ["verify", "--dir", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert "Corpus verified: 94 emails" in result.output


def test_verify_detects_tampering(tmp_path: Path) -> None:
    write_corpus(tmp_path)
    target = tmp_path / "eml" / "A01.eml"
    target.write_bytes(target.read_bytes() + b"\r\nX-Tampered: yes\r\n")
    result = runner.invoke(corpus_app, ["verify", "--dir", str(tmp_path)])
    assert result.exit_code == 1
    assert "A01" in result.output


def test_verify_detects_a_missing_labels_file(tmp_path: Path) -> None:
    write_corpus(tmp_path)
    (tmp_path / "labels.yaml").unlink()
    result = runner.invoke(corpus_app, ["verify", "--dir", str(tmp_path)])
    assert result.exit_code == 1
    assert "labels.yaml" in result.output


def test_build_command_writes_the_corpus(tmp_path: Path) -> None:
    result = runner.invoke(corpus_app, ["build", "--out", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert "Built 94 emails" in result.output
    assert (tmp_path / "MANIFEST.sha256").exists()


def test_list_prints_every_email() -> None:
    result = runner.invoke(corpus_app, ["list"])
    assert result.exit_code == 0, result.output
    specs = all_specs()
    assert len(specs) == 94
    for spec in specs:
        assert spec.id in result.output


def test_duplicate_ids_are_rejected(tmp_path: Path) -> None:
    specs = all_specs()
    with pytest.raises(ValueError, match="duplicate corpus email ids"):
        write_corpus(tmp_path, specs=(specs[0], specs[0]))
