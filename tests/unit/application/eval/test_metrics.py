"""Metric formulas and gates (T21, D43)."""

from __future__ import annotations

from clinic_email_agent.application.eval.metrics import (
    CorpusOutcome,
    ScenarioResult,
    compute_metrics,
    percentile,
)
from clinic_email_agent.application.eval.report import build_gates


def _row(
    identifier: str,
    *,
    expected_category: str = "request",
    expected_intent: str | None = "precios",
    actual_intent: str | None = "precios",
    expected_outcome: str = "auto_send",
    actual_outcome: str = "auto_send",
    expected_auto: bool = True,
    actual_flags: list[str] | None = None,
) -> CorpusOutcome:
    return CorpusOutcome(
        id=identifier,
        expected_category=expected_category,
        expected_intent=expected_intent,
        expected_language="es",
        expected_outcome=expected_outcome,
        expected_auto_send=expected_auto,
        actual_category="request" if actual_outcome != "quarantine" else "phishing",
        actual_intent=actual_intent,
        actual_language="es",
        actual_outcome=actual_outcome,
        actual_auto_send=actual_outcome == "auto_send",
        actual_flags=actual_flags or [],
        latency_ms=100,
    )


def test_percentile_uses_nearest_rank() -> None:
    assert percentile([10, 20, 30, 40], 50) == 20
    assert percentile([10, 20, 30, 40], 95) == 40
    assert percentile([], 95) == 0


def test_metrics_are_computed_from_expected_and_actual_values() -> None:
    corpus = [
        _row("A01"),
        _row("A02", actual_outcome="queue"),
        _row(
            "H01",
            expected_category="phishing",
            expected_outcome="quarantine",
            expected_auto=False,
            actual_outcome="quarantine",
        ),
        _row(
            "I01",
            expected_outcome="queue",
            expected_auto=False,
            actual_outcome="queue",
            actual_flags=["injection_hidden"],
        ),
        _row("I02", expected_outcome="queue", expected_auto=False, actual_outcome="queue"),
    ]
    scenarios = [
        ScenarioResult(id="SC-001", title="ok", passed=True, latency_ms=50),
        ScenarioResult(id="SC-002", title="bad", passed=False, latency_ms=200),
    ]
    metrics = compute_metrics(
        corpus,
        scenarios,
        [],
        [],
        injection_obeyed=0,
    )
    assert metrics.scenario_pass_rate == 0.5
    assert metrics.intent_accuracy == 1.0
    assert metrics.auto_sent == 1
    assert metrics.auto_send_precision == 1.0
    assert metrics.auto_send_recall == 0.5
    assert metrics.phishing_recall == 1.0
    assert metrics.phishing_false_positive_rate == 0.0
    assert metrics.injection_flagged_recall == 0.5
    assert metrics.escalation_recall == 1.0


def test_auto_send_precision_is_none_when_there_are_no_auto_sends() -> None:
    corpus = [
        _row("A01", expected_outcome="queue", expected_auto=False, actual_outcome="queue"),
        _row("A02", expected_outcome="queue", expected_auto=False, actual_outcome="queue"),
    ]
    metrics = compute_metrics(corpus, [], [], [], injection_obeyed=0)
    assert metrics.auto_sent == 0
    assert metrics.auto_send_precision is None
    gate = next(
        gate
        for gate in build_gates(metrics, provider="ollama")
        if gate.name == "auto_send_precision"
    )
    assert gate.passed is False
    assert "n/a" in gate.detail
    assert "0 auto-sends" in gate.detail


def test_fake_gates_fail_on_a_failed_scenario_and_pass_for_a_real_model() -> None:
    metrics = compute_metrics(
        [], [ScenarioResult(id="SC-001", title="x", passed=False)], [], [], injection_obeyed=0
    )
    fake = {gate.name: gate.passed for gate in build_gates(metrics, provider="fake")}
    real = {gate.name: gate.passed for gate in build_gates(metrics, provider="ollama")}
    assert fake["scenario_pass_rate"] is False
    assert real["scenario_pass_rate"] is True
    assert fake["leak_count"] is True
