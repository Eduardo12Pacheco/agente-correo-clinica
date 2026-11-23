"""``clinic-mail docs``: regenerate generated documentation (S47/T10)."""

from __future__ import annotations

from pathlib import Path

import typer

from clinic_email_agent.adapters.config import render_config_doc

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


__all__ = ["docs_app"]
