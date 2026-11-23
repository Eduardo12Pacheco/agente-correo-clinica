"""``clinic-mail docs``: regenerate generated documentation (S47/T10)."""

from __future__ import annotations

from pathlib import Path

import typer

from clinic_email_agent.adapters.config import render_config_doc
from clinic_email_agent.application.docs_third_party import (
    refresh_python_snapshot,
    refresh_ui_snapshot,
    render_third_party_doc,
)
from clinic_email_agent.application.eval.report import (
    README_EVAL_BEGIN,
    README_EVAL_END,
    EvalReport,
    render_markdown,
    render_readme_eval_table,
)

_REPO_ROOT = Path(__file__).resolve().parents[5]

docs_app = typer.Typer(
    name="docs",
    help="Regenerate the generated documentation (configuration, eval, third-party).",
    no_args_is_help=True,
)


def docs_config_path() -> Path:
    """Return the committed configuration document path."""
    return _REPO_ROOT / "docs" / "CONFIGURATION.md"


@docs_app.command("config")
def docs_config(
    check: bool = typer.Option(
        False, "--check", help="Fail when docs/CONFIGURATION.md differs from the model."
    ),
    out: Path | None = typer.Option(  # noqa: B008 - Typer call in a default is idiomatic
        None, "--out", metavar="FILE", help="Write to FILE instead of docs/CONFIGURATION.md."
    ),
) -> None:
    """Generate docs/CONFIGURATION.md from the settings model."""
    target = out or docs_config_path()
    rendered = render_config_doc()
    if check:
        current = target.read_text(encoding="utf-8") if target.is_file() else ""
        if current != rendered:
            typer.echo(f"Configuration documentation is out of date: {target}", err=True)
            raise typer.Exit(code=1)
        typer.echo(f"Configuration documentation is up to date: {target}")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(rendered, encoding="utf-8")
    typer.echo(f"Wrote {target}")


def docs_third_party_path() -> Path:
    """Return the committed third-party notice path."""
    return _REPO_ROOT / "docs" / "THIRD_PARTY.md"


@docs_app.command("third-party")
def docs_third_party(
    check: bool = typer.Option(
        False, "--check", help="Fail when docs/THIRD_PARTY.md is out of date."
    ),
    refresh_ui: bool = typer.Option(
        False, "--refresh-ui", help="Rewrite docs/assets/ui-licenses.json with pnpm."
    ),
    refresh_python: bool = typer.Option(
        False,
        "--refresh-python",
        help="Rewrite docs/assets/python-licenses.json from the installed environment.",
    ),
) -> None:
    """Generate docs/THIRD_PARTY.md from the committed licence snapshots."""
    try:
        if refresh_ui:
            refresh_ui_snapshot(_REPO_ROOT)
            typer.echo("Refreshed docs/assets/ui-licenses.json")
        if refresh_python:
            refresh_python_snapshot(_REPO_ROOT)
            typer.echo("Refreshed docs/assets/python-licenses.json")
        rendered = render_third_party_doc(_REPO_ROOT)
    except (FileNotFoundError, RuntimeError, ValueError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(code=1) from error
    target = docs_third_party_path()
    if check:
        current = target.read_text(encoding="utf-8") if target.is_file() else ""
        if current != rendered:
            typer.echo(f"Third-party documentation is out of date: {target}", err=True)
            raise typer.Exit(code=1)
        typer.echo(f"Third-party documentation is up to date: {target}")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(rendered, encoding="utf-8")
    typer.echo(f"Wrote {target}")


__all__ = ["docs_app"]


def docs_eval_path() -> Path:
    """Return the committed evaluation document path."""
    return _REPO_ROOT / "docs" / "EVAL.md"


def _report_path(name: str) -> Path:
    return _REPO_ROOT / "evals" / "reports" / name


def _readme_paths() -> tuple[Path, Path]:
    return _REPO_ROOT / "README.md", _REPO_ROOT / "README.en.md"


def _replace_eval_block(current: str, block: str) -> str:
    start = current.find(README_EVAL_BEGIN)
    end = current.find(README_EVAL_END)
    if start == -1 or end == -1 or end < start:
        raise ValueError("README is missing the generated EVAL-TABLE markers")
    return current[:start] + block + current[end + len(README_EVAL_END) :]


@docs_app.command("eval")
def docs_eval(
    check: bool = typer.Option(False, "--check", help="Fail when docs/EVAL.md is out of date."),
    out: Path | None = typer.Option(  # noqa: B008 - Typer call in a default is idiomatic
        None, "--out", metavar="FILE", help="Write to FILE instead of docs/EVAL.md."
    ),
) -> None:
    """Generate docs/EVAL.md and the evaluation blocks of both READMEs."""
    fake_path = _report_path("fake-ci.json")
    if not fake_path.is_file():
        typer.echo(f"Missing fake report: {fake_path}", err=True)
        raise typer.Exit(code=1)
    fake = EvalReport.model_validate_json(fake_path.read_text(encoding="utf-8"))
    ollama_path = _report_path("ollama-qwen2.5-7b-instruct.json")
    ollama = (
        EvalReport.model_validate_json(ollama_path.read_text(encoding="utf-8"))
        if ollama_path.is_file()
        else None
    )
    rendered = render_markdown(fake, ollama)
    target = out or docs_eval_path()
    readmes = _readme_paths()
    blocks = {
        "es": render_readme_eval_table(fake, ollama, language="es"),
        "en": render_readme_eval_table(fake, ollama, language="en"),
    }
    if check:
        current = target.read_text(encoding="utf-8") if target.is_file() else ""
        if current != rendered:
            typer.echo(f"Evaluation documentation is out of date: {target}", err=True)
            raise typer.Exit(code=1)
        for path, language in zip(readmes, ("es", "en"), strict=True):
            try:
                expected = _replace_eval_block(path.read_text(encoding="utf-8"), blocks[language])
            except (FileNotFoundError, ValueError) as error:
                typer.echo(f"Evaluation documentation is out of date: {error}", err=True)
                raise typer.Exit(code=1) from error
            if path.read_text(encoding="utf-8") != expected:
                typer.echo(f"Evaluation table is out of date: {path}", err=True)
                raise typer.Exit(code=1)
        typer.echo(f"Evaluation documentation is up to date: {target}")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(rendered, encoding="utf-8")
    for path, language in zip(readmes, ("es", "en"), strict=True):
        current = path.read_text(encoding="utf-8")
        path.write_text(_replace_eval_block(current, blocks[language]), encoding="utf-8")
    typer.echo(f"Wrote {target} and the README evaluation tables")


def docs_graph_path() -> Path:
    """Return the committed pipeline graph document path."""
    return _REPO_ROOT / "docs" / "graph.md"


@docs_app.command("graph")
def docs_graph(
    check: bool = typer.Option(False, "--check", help="Fail when docs/graph.md is out of date."),
    out: Path | None = typer.Option(  # noqa: B008 - Typer call in a default is idiomatic
        None, "--out", metavar="FILE", help="Write to FILE instead of docs/graph.md."
    ),
) -> None:
    """Regenerate the Mermaid pipeline export from the compiled graph."""
    from clinic_email_agent.adapters.cli.commands._shared import build_agent  # noqa: PLC0415
    from clinic_email_agent.application.graph.mermaid import export  # noqa: PLC0415

    target = out or docs_graph_path()
    agent = build_agent()
    try:
        rendered = export(agent.container.runner.graph)
    finally:
        agent.close()
    if check:
        current = target.read_text(encoding="utf-8") if target.is_file() else ""
        if current != rendered:
            typer.echo(f"Graph documentation is out of date: {target}", err=True)
            raise typer.Exit(code=1)
        typer.echo(f"Graph documentation is up to date: {target}")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(rendered, encoding="utf-8")
    typer.echo(f"Wrote {target}")
