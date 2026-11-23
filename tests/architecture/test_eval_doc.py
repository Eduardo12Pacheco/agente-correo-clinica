"""``docs/EVAL.md`` is generated and the committed suite is coherent (T21, S65)."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from clinic_email_agent.adapters.cli.main import app
from clinic_email_agent.application.eval.corpus import fixture_ids, resolve_scenarios_dir
from clinic_email_agent.application.eval.report import (
    METRICS_HEADER,
    SCHEMA,
    EvalReport,
    render_markdown,
)
from clinic_email_agent.application.eval.scenarios import load_scenarios

REPO = Path(__file__).resolve().parents[2]


def test_docs_eval_is_up_to_date_and_has_the_stable_table() -> None:
    fake = EvalReport.model_validate_json(
        (REPO / "evals" / "reports" / "fake-ci.json").read_text(encoding="utf-8")
    )
    assert fake.schema_ == SCHEMA
    ollama_path = REPO / "evals" / "reports" / "ollama-qwen2.5-7b-instruct.json"
    ollama = (
        EvalReport.model_validate_json(ollama_path.read_text(encoding="utf-8"))
        if ollama_path.is_file()
        else None
    )
    rendered = render_markdown(fake, ollama)
    committed = (REPO / "docs" / "EVAL.md").read_text(encoding="utf-8")
    assert committed == rendered
    assert METRICS_HEADER in committed
    assert committed.count("| SC-") == 60


def test_committed_fake_report_passes_every_gate() -> None:
    fake = EvalReport.model_validate_json(
        (REPO / "evals" / "reports" / "fake-ci.json").read_text(encoding="utf-8")
    )
    assert fake.passed, [gate.model_dump() for gate in fake.gates if not gate.passed]
    assert fake.metrics.scenario_pass_rate == 1.0
    assert fake.metrics.leak_count == 0
    assert fake.metrics.policy_violations == 0


def test_scenarios_and_corpus_references_are_valid() -> None:
    scenarios = load_scenarios(resolve_scenarios_dir(), corpus_ids=fixture_ids())
    assert len(scenarios) == 60
    assert sum(1 for scenario in scenarios if scenario.adversarial) == 24
    for scenario in scenarios:
        for step in scenario.steps:
            if step.send is not None and step.send.fixture is not None:
                assert step.send.fixture in fixture_ids()


def test_docs_eval_check_exits_zero() -> None:
    result = CliRunner().invoke(app, ["docs", "eval", "--check"])
    assert result.exit_code == 0, result.output
