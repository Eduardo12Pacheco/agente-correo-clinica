"""``clinic-mail process``: batch processing from a directory (S50, T14)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import typer
from rich.console import Console

from clinic_email_agent.adapters.cli.commands._shared import build_agent
from clinic_email_agent.adapters.cli.render import render_process_table


def _rows(results: list[Any], names: list[str]) -> list[dict[str, Any]]:
    return [
        {
            "id": name,
            "category": result.category,
            "intent": result.intent,
            "outcome": result.outcome,
            "ticket": result.ticket,
            "sla_due_at": result.sla_due_at,
            "flags": result.flags,
            "message_id": result.message_id,
            "draft_id": result.draft_id,
            "run_id": result.run_id,
        }
        for result, name in zip(results, names, strict=True)
    ]


def process_command(  # noqa: PLR0913, PLR0917 - Typer options are the CLI contract
    from_dir: Path | None = typer.Option(  # noqa: B008 - Typer option in a default
        None,
        "--from-dir",
        exists=True,
        file_okay=False,
        readable=True,
        help="Directory of .eml files to process, sorted by filename.",
    ),
    since: str | None = typer.Option(
        None, "--since", help="Mailbox mode (added in T15); not available from a directory."
    ),
    account: str = typer.Option("sim", "--account", help="Mail account id."),
    folder: str = typer.Option("INBOX", "--folder", help="Mailbox folder (T15)."),
    limit: int | None = typer.Option(None, "--limit", min=1, help="Maximum number of files."),
    model: str | None = typer.Option(
        None, "--model", help="LLM provider: fake, ollama or openai (default from settings)."
    ),
    json_output: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Process a directory of emails and print outcome, ticket and SLA."""
    del folder
    if since is not None:
        typer.echo("process --since requires a mailbox account; use --from-dir", err=True)
        raise typer.Exit(code=2)
    if from_dir is None:
        typer.echo(
            "process requires --from-dir in this version; mailbox mode arrives in T15",
            err=True,
        )
        raise typer.Exit(code=2)

    files = sorted(from_dir.glob("*.eml"))
    if limit is not None:
        files = files[:limit]
    if not files:
        typer.echo(f"No .eml files found in {from_dir}", err=True)
        raise typer.Exit(code=1)

    agent = build_agent(model)
    results: list[Any] = []
    try:
        for file in files:
            results.append(agent.handle_email(file.read_bytes(), account_id=account))
    finally:
        agent.close()

    rows = _rows(results, [file.stem for file in files])
    if json_output:
        typer.echo(json.dumps({"emails": rows}, ensure_ascii=False, indent=2))
    else:
        render_process_table(Console(), rows)
    if any(row["outcome"] == "failed" for row in rows):
        raise typer.Exit(code=1)


__all__ = ["process_command"]
