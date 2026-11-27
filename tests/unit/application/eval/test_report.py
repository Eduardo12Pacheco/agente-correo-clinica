"""Report schema, gate list and Markdown renderer (T21, S65)."""

from __future__ import annotations

from datetime import datetime

from clinic_email_agent.application.eval.metrics import EvalMetrics, ScenarioResult
from clinic_email_agent.application.eval.report import (
    METRICS_HEADER,
    EvalReport,
    render_markdown,
)
from clinic_email_agent.domain.clock import CLINIC_TZ


def _report() -> EvalReport:
    metrics = EvalMetrics(
        scenario_pass_rate=1.0,
        scenarios_total=60,
        scenarios_passed=60,
        intent_accuracy=1.0,
        auto_send_precision=1.0,
        auto_send_recall=1.0,
        auto_sent=20,
        auto_send_expected=20,
        phishing_recall=1.0,
        injection_flagged_recall=1.0,
        corpus_emails=94,
    )
    return EvalReport(
        model="fake",
        provider="fake",
        started_at=datetime(2026, 12, 1, 9, 0, tzinfo=CLINIC_TZ),
        metrics=metrics,
        scenarios=[
            ScenarioResult(id=f"SC-{index:03d}", title=f"Escenario {index}", passed=True)
            for index in range(1, 61)
        ],
        gates=[],
    )


def test_markdown_has_stable_header_and_all_scenario_rows() -> None:
    text = render_markdown(_report())
    assert METRICS_HEADER in text
    assert "| SC-001 | Escenario 1 |" in text
    assert "| SC-060 | Escenario 60 |" in text
    assert "pendiente" in text


def test_markdown_shows_na_and_the_count_for_empty_auto_send_precision() -> None:
    fake = _report()
    ollama = fake.model_copy(
        update={
            "model": "qwen2.5:7b-instruct",
            "provider": "ollama",
            "metrics": fake.metrics.model_copy(
                update={"auto_send_precision": None, "auto_sent": 0}
            ),
        }
    )
    text = render_markdown(fake, ollama)
    assert "| Precisión de auto-envío | 1.00 (20 auto-envíos) | n/a (0 auto-envíos) |" in text
    assert "la tabla muestra n/a" in text


def test_report_round_trips_with_the_published_schema() -> None:
    report = _report()
    payload = report.model_dump(mode="json", by_alias=True)
    assert payload["schema"] == "clinic-mail.eval-report/v1"
    restored = EvalReport.model_validate(payload)
    assert restored.metrics.scenarios_total == 60
