"""Documentation deliverables of T23 (S73, S74).

These are architecture tests on purpose: they pin the Spanish-first documentation
surface, the generated evaluation block of both READMEs, the ADR structure, the
project-native SVG assets and the committed screenshots/GIF. They run without a
browser or a model.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from clinic_email_agent.application.eval.report import (
    EvalReport,
    render_readme_eval_table,
)

REPO = Path(__file__).resolve().parents[2]
DOCS = REPO / "docs"
ASSETS = DOCS / "assets"

README_ES = REPO / "README.md"
README_EN = REPO / "README.en.md"

REQUIRED_DOCS = (
    "ARCHITECTURE.md",
    "CONFIGURATION.md",
    "POLICY.md",
    "EVAL.md",
    "CHANNELS.md",
    "SDK.md",
    "PACKAGING.md",
    "THIRD_PARTY.md",
    "TROUBLESHOOTING.md",
    "graph.md",
)

SCREENS = (
    "bandeja",
    "bandeja-contexto",
    "borradores",
    "borrador-editor",
    "simulador",
    "pacientes",
    "auditoria",
    "trazas",
    "evaluacion",
    "ajustes",
    "login",
)

DISCLAIMER = "Clínica ficticia con datos sintéticos — demostración de portafolio."

_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_PLACEHOLDER_RE = re.compile(r"\b(TODO|FIXME|XXX)\b")
_ABS_PATH_RE = re.compile(r"(/home/|/Users/|C:\\\\Users)")


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _markdown_files() -> list[Path]:
    return [README_ES, README_EN, *sorted(DOCS.glob("*.md")), *sorted((DOCS / "adr").glob("*.md"))]


def test_spanish_readme_is_short_and_english_mirror_is_cross_linked() -> None:
    assert README_ES.is_file()
    assert README_EN.is_file()
    spanish = _read(README_ES)
    english = _read(README_EN)
    assert len(spanish.splitlines()) <= 170, "README.md must stay within 170 lines"
    assert "README.en.md" in spanish
    assert "README.md" in english
    assert DISCLAIMER in spanish
    assert DISCLAIMER in english


def test_required_documents_exist() -> None:
    missing = [name for name in REQUIRED_DOCS if not (DOCS / name).is_file()]
    assert missing == []


def test_every_relative_link_resolves() -> None:
    broken: list[str] = []
    for path in _markdown_files():
        for match in _LINK_RE.finditer(_read(path)):
            target = match.group(1)
            if target.startswith(("http://", "https://", "mailto:", "tel:", "#")):
                continue
            if target.startswith("<") or "{" in target:
                continue
            relative = target.split("#", 1)[0]
            if not (path.parent / relative).exists():
                broken.append(f"{path.relative_to(REPO)} -> {target}")
    assert broken == []


def test_adrs_have_the_four_sections_and_there_are_at_least_seven() -> None:
    adrs = sorted(
        path
        for path in (DOCS / "adr").glob("*.md")
        if path.name[:4].isdigit() and path.name[:4] != "0000"
    )
    assert len(adrs) >= 7
    # ADRs in this repo are written in Spanish, with the English headings as an
    # accepted alternative for future contributions.
    required = (
        ("## Context", "## Contexto"),
        ("## Decision", "## Decisión"),
        ("## Consequences", "## Consecuencias"),
        ("## Alternatives considered", "## Alternativas consideradas"),
    )
    for adr in adrs:
        text = _read(adr)
        missing = [pair[0] for pair in required if not any(heading in text for heading in pair)]
        assert missing == [], f"{adr.name} is missing {missing}"


def test_hero_and_logo_are_well_formed_svgs_for_both_themes() -> None:
    for theme in ("light", "dark"):
        path = ASSETS / f"hero-{theme}.svg"
        assert path.is_file(), f"missing {path.name}"
        root = ET.parse(path).getroot()  # noqa: S314 - repository-owned, committed SVG
        assert root.tag.endswith("svg")
        assert root.get("data-theme") == theme
        assert root.get("width") == "1280"
        assert root.get("height") == "320"
        text = _read(path)
        assert "agente-correo-clinica" in text
        for chip in ("Ingesta", "Seguridad", "Agente", "Aprobación"):
            assert chip in text
    logo = ASSETS / "logo.svg"
    assert logo.is_file()
    root = ET.parse(logo).getroot()  # noqa: S314 - repository-owned, committed SVG
    assert root.tag.endswith("svg")


def test_docs_have_no_placeholders_or_owner_absolute_paths() -> None:
    offenders: list[str] = []
    for path in _markdown_files():
        text = _read(path)
        if _PLACEHOLDER_RE.search(text):
            offenders.append(f"{path.relative_to(REPO)}: placeholder")
        if _ABS_PATH_RE.search(text):
            offenders.append(f"{path.relative_to(REPO)}: absolute home path")
    for report in sorted((REPO / "evals" / "reports").glob("*.json")):
        if _ABS_PATH_RE.search(_read(report)):
            offenders.append(f"{report.relative_to(REPO)}: absolute home path")
    assert offenders == []


def test_screenshots_and_demo_gif_are_committed() -> None:
    missing = [
        f"{screen}-{theme}.png"
        for screen in SCREENS
        for theme in ("light", "dark")
        if not (ASSETS / "screenshots" / f"{screen}-{theme}.png").is_file()
    ]
    assert missing == []
    for screen in SCREENS:
        for theme in ("light", "dark"):
            path = ASSETS / "screenshots" / f"{screen}-{theme}.png"
            assert path.stat().st_size > 5_000, f"{path.name} looks empty"
    gif = ASSETS / "demo.gif"
    assert gif.is_file()
    assert gif.stat().st_size <= 6 * 1024 * 1024
    assert (REPO / "scripts" / "make_gif.sh").is_file()
    assert (REPO / "ui" / "e2e" / "capture.spec.ts").is_file()
    assert (REPO / "ui" / "e2e" / "visual.spec.ts").is_file()


def test_readmes_and_changelog_state_the_published_release_honestly() -> None:
    spanish = _read(README_ES)
    english = _read(README_EN)
    changelog = _read(REPO / "CHANGELOG.md")

    assert "pendiente" not in spanish.lower()
    assert "nunca se construyeron" not in spanish
    assert "Linux x64, macOS arm64 y Windows x64, verificados en CI" in spanish
    assert "uv sync --frozen --extra openai && pnpm -C ui build" in spanish
    assert "not published yet" not in english
    assert "never built" not in english
    assert "Linux x64, macOS arm64 and Windows x64, verified in CI" in english
    assert "uv sync --frozen --extra openai && pnpm -C ui build" in english

    assert "Primera versión pública" in changelog
    assert "no publicada" not in changelog.lower()


def test_generated_readme_eval_blocks_are_up_to_date() -> None:
    fake = EvalReport.model_validate_json(
        (REPO / "evals" / "reports" / "fake-ci.json").read_text(encoding="utf-8")
    )
    ollama_path = REPO / "evals" / "reports" / "ollama-qwen2.5-7b-instruct.json"
    ollama = (
        EvalReport.model_validate_json(ollama_path.read_text(encoding="utf-8"))
        if ollama_path.is_file()
        else None
    )
    assert render_readme_eval_table(fake, ollama, language="es") in _read(README_ES)
    assert render_readme_eval_table(fake, ollama, language="en") in _read(README_EN)
