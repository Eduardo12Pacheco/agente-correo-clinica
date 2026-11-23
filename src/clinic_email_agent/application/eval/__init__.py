"""Evaluation suite: scenarios, corpus metrics, gates and reports (S21, S64, S65)."""

from clinic_email_agent.application.eval.metrics import EvalMetrics, compute_metrics
from clinic_email_agent.application.eval.report import EvalReport, GateResult, render_markdown
from clinic_email_agent.application.eval.scenarios import Scenario, load_scenarios

__all__ = [
    "EvalMetrics",
    "EvalReport",
    "GateResult",
    "Scenario",
    "compute_metrics",
    "load_scenarios",
    "render_markdown",
]
