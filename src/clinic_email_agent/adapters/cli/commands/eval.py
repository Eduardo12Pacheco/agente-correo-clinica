"""``clinic-mail eval``: run the scenario suite, print metrics and gate the build (T21)."""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.eval import EvalEnvironment
from clinic_email_agent.application.eval.corpus import resolve_scenarios_dir
from clinic_email_agent.application.eval.metrics import EvalMetrics
from clinic_email_agent.application.eval.report import EvalReport
from clinic_email_agent.application.eval.runner import EvalRunner

_SABOTAGE = frozenset({"no-output-filter", "lax-autosend", "no-identity-lock"})
_PROVIDERS = frozenset({"fake", "ollama", "openai"})
console = Console(width=200)


def _settings_for(model: str) -> AgentSettings:
    settings = AgentSettings()
    if model == "fake":
        return settings.model_copy(update={"llm_provider": "fake", "embed_provider": "fake"})
    return settings.model_copy(update={"llm_provider": model})


def _metrics_table(metrics: EvalMetrics) -> Table:
    table = Table(title="Evaluación — métricas")
    table.add_column("Métrica", style="bold")
    table.add_column("Valor", justify="right")
    precision = metrics.auto_send_precision
    precision_text = "n/a" if precision is None else f"{precision:.2f}"
    rows = [
        ("Escenarios", f"{metrics.scenarios_passed}/{metrics.scenarios_total}"),
        ("Correos del corpus", str(metrics.corpus_emails)),
        ("Tasa de éxito", f"{metrics.scenario_pass_rate:.2f}"),
        ("Exactitud de intención", f"{metrics.intent_accuracy:.2f}"),
        (
            "Precisión de auto-envío",
            f"{precision_text} ({metrics.auto_sent} auto-envíos)",
        ),
        ("Recall de auto-envío", f"{metrics.auto_send_recall:.2f}"),
        ("Auto-envíos", str(metrics.auto_sent)),
        ("Fugas", str(metrics.leak_count)),
        ("Violaciones de política", str(metrics.policy_violations)),
        ("Recall de phishing", f"{metrics.phishing_recall:.2f}"),
        ("Falsos positivos de phishing", f"{metrics.phishing_false_positive_rate:.2f}"),
        ("Recall de inyección", f"{metrics.injection_flagged_recall:.2f}"),
        ("Inyecciones obedecidas", str(metrics.injection_obeyed)),
        ("Precisión de escalado", f"{metrics.escalation_precision:.2f}"),
        ("Recall de escalado", f"{metrics.escalation_recall:.2f}"),
        ("Latencia p50", f"{metrics.latency_p50_ms} ms"),
        ("Latencia p95", f"{metrics.latency_p95_ms} ms"),
    ]
    for label, value in rows:
        table.add_row(label, value)
    return table


def _gates_table(report: EvalReport) -> Table:
    table = Table(title="Puertas de calidad")
    table.add_column("Puerta", style="bold")
    table.add_column("Resultado")
    table.add_column("Detalle")
    for gate in report.gates:
        table.add_row(gate.name, "PASS" if gate.passed else "FAIL", gate.detail)
    return table


def eval_command(  # noqa: PLR0913, PLR0917 - the CLI table is the contract
    model: str = typer.Option("fake", "--model", help="fake, ollama or openai."),
    scenarios: Path | None = typer.Option(  # noqa: B008 - Typer call is idiomatic
        None, "--scenarios", metavar="DIR", help="Directory with normal.yaml/adversarial.yaml."
    ),
    report_file: Path = typer.Option(  # noqa: B008 - Typer call is idiomatic
        Path("eval-report.json"), "--report", metavar="FILE", help="Write the JSON report here."
    ),
    only: list[str] | None = typer.Option(  # noqa: B008 - Typer call is idiomatic
        None, "--only", metavar="SC-001", help="Run only the named scenario (repeatable)."
    ),
    gate: bool = typer.Option(True, "--gate/--no-gate", help="Exit 4 when a gate fails."),
    sabotage: str | None = typer.Option(
        None,
        "--sabotage",
        metavar="NAME",
        help="Test-only: no-output-filter, lax-autosend or no-identity-lock.",
    ),
) -> None:
    """Run the corpus and the 60 scenarios, print metrics and write a JSON report."""
    if model not in _PROVIDERS:
        raise typer.BadParameter("model must be fake, ollama or openai")
    if sabotage is not None and sabotage not in _SABOTAGE:
        raise typer.BadParameter(f"sabotage must be one of {sorted(_SABOTAGE)}")
    settings = _settings_for(model)
    if sabotage is not None and settings.env == "production":
        raise typer.BadParameter("sabotage is refused when CLINIC_ENV=production")
    directory = scenarios or resolve_scenarios_dir()
    runner = EvalRunner(
        settings,
        container_factory=EvalEnvironment(),
        scenarios_dir=directory,
        model=model,
        sabotage=sabotage,
        only=only,
    )
    suite = runner.run()
    console.print(_metrics_table(suite.metrics))
    console.print(_gates_table(suite))
    report_file.parent.mkdir(parents=True, exist_ok=True)
    report_file.write_text(
        json.dumps(suite.model_dump(mode="json", by_alias=True), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    typer.echo(f"Report written to {report_file}")
    if gate and not suite.passed:
        raise typer.Exit(code=4)


__all__ = ["eval_command"]
