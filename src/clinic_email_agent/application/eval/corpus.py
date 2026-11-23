"""Corpus access for the evaluation suite (S63, D43).

The committed ``corpus/`` directory is available in a source checkout and is
also force-included in the wheel as ``clinic_email_agent/sample_data/corpus``.
Paths resolve through ``importlib.resources`` first so the CLI, the API and the
PyInstaller bundle all find the same bytes, with the repository path as the
source-checkout fallback.
"""

from __future__ import annotations

from importlib import resources
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field

_REPO_ROOT = Path(__file__).resolve().parents[4]


class CorpusLabel(BaseModel):
    """Ground truth of one corpus email (``labels.yaml``)."""

    model_config = ConfigDict(extra="forbid")

    category: str
    intent: str | None = None
    language: str
    outcome: str
    auto_send: bool
    flags_include: list[str] = Field(default_factory=list)
    notes: str = ""


def _resource_root() -> Path | None:
    try:
        root = resources.files("clinic_email_agent.sample_data").joinpath("corpus")
    except (ModuleNotFoundError, AttributeError):
        return None
    candidate = Path(str(root))
    return candidate if candidate.is_dir() else None


def resolve_corpus_dir() -> Path:
    """Return the corpus directory, preferring the packaged copy."""
    packaged = _resource_root()
    if packaged is not None:
        return packaged
    return _REPO_ROOT / "corpus"


def resolve_scenarios_dir() -> Path:
    """Return ``evals/scenarios`` packaged in the wheel or in the source tree."""
    try:
        root = resources.files("clinic_email_agent.sample_data").joinpath("evals", "scenarios")
    except (ModuleNotFoundError, AttributeError):
        root = None
    if root is not None and Path(str(root)).is_dir():
        return Path(str(root))
    return _REPO_ROOT / "evals" / "scenarios"


def load_labels(corpus_dir: Path | None = None) -> dict[str, CorpusLabel]:
    """Read ``labels.yaml`` as typed labels keyed by email id."""
    root = corpus_dir or resolve_corpus_dir()
    raw: Any = yaml.safe_load((root / "labels.yaml").read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("emails"), dict):
        raise ValueError("corpus labels.yaml must contain an 'emails' mapping")
    return {
        str(email_id): CorpusLabel.model_validate(payload)
        for email_id, payload in raw["emails"].items()
    }


def fixture_paths(corpus_dir: Path | None = None) -> dict[str, Path]:
    """Return every ``<ID>.eml`` keyed by id, sorted."""
    root = corpus_dir or resolve_corpus_dir()
    return {path.stem: path for path in sorted((root / "eml").glob("*.eml"))}


def fixture_ids(corpus_dir: Path | None = None) -> set[str]:
    """Return the corpus ids (used to validate scenario references)."""
    return set(fixture_paths(corpus_dir))


__all__ = [
    "CorpusLabel",
    "fixture_ids",
    "fixture_paths",
    "load_labels",
    "resolve_corpus_dir",
    "resolve_scenarios_dir",
]
