"""The committed Mermaid export must match the compiled graph (S41)."""

from __future__ import annotations

from pathlib import Path

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.container import build_container
from clinic_email_agent.application.graph.mermaid import export

ROOT = Path(__file__).resolve().parents[2]


def test_committed_graph_matches_the_compiled_pipeline(tmp_path: Path) -> None:
    settings = AgentSettings(
        home=tmp_path / "home", llm_provider="fake", embed_provider="fake"
    )
    container = build_container(settings)
    try:
        rendered = export(container.runner.graph)
    finally:
        container.close()
    committed = (ROOT / "docs" / "graph.md").read_text(encoding="utf-8")
    assert committed == rendered
