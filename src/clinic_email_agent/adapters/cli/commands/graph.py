"""``clinic-mail graph``: Mermaid export and drift check (S41, T14)."""

from __future__ import annotations

from pathlib import Path

import typer

from clinic_email_agent.adapters.cli.commands._shared import build_agent
from clinic_email_agent.application.graph.mermaid import export


def graph_command(
    mermaid: bool = typer.Option(False, "--mermaid", help="Print the Mermaid diagram."),
    check: Path | None = typer.Option(  # noqa: B008 - Typer option in a default
        None, "--check", metavar="FILE", help="Fail when FILE differs from the export."
    ),
) -> None:
    """Print the compiled pipeline as Mermaid or verify a committed file."""
    if not mermaid and check is None:
        typer.echo("graph requires --mermaid or --check FILE", err=True)
        raise typer.Exit(code=2)
    agent = build_agent()
    try:
        rendered = export(agent.container.runner.graph)
    finally:
        agent.close()
    if mermaid:
        typer.echo(rendered)
    if check is not None:
        current = check.read_text(encoding="utf-8") if check.is_file() else ""
        if current != rendered:
            typer.echo(f"Graph export is out of date: {check}", err=True)
            raise typer.Exit(code=1)
        typer.echo(f"Graph export is up to date: {check}")


__all__ = ["graph_command"]
