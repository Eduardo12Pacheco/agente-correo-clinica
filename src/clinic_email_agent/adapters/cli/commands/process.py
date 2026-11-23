"""``clinic-mail process``: batch processing from a directory (S50, T14)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import typer
from rich.console import Console

from clinic_email_agent.adapters.cli.commands._shared import build_agent, build_agent_for_account
from clinic_email_agent.adapters.cli.render import render_process_table
from clinic_email_agent.adapters.mail.factory import create_mailbox
from clinic_email_agent.application.services.ingestion import (
    IngestionService,
    IngestionSettings,
)
from clinic_email_agent.domain.clock import CLINIC_TZ
from clinic_email_agent.domain.errors import ChannelDisabled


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
        None, "--since", help="Mailbox mode: process messages received since an ISO instant."
    ),
    account: str = typer.Option("sim", "--account", help="Mail account id."),
    folder: str = typer.Option("INBOX", "--folder", help="Mailbox folder for --since mode."),
    limit: int | None = typer.Option(None, "--limit", min=1, help="Maximum number of files."),
    model: str | None = typer.Option(
        None, "--model", help="LLM provider: fake, ollama or openai (default from settings)."
    ),
    json_output: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Process a directory of emails or a mailbox window, then print the outcomes."""
    if since is not None and from_dir is not None:
        typer.echo("use either --from-dir or --since, not both", err=True)
        raise typer.Exit(code=2)
    if from_dir is None:
        # Mailbox mode: --since limits the window, otherwise continue from the
        # persisted last_uid (S7).
        _process_mailbox(
            since,
            account=account,
            folder=folder,
            limit=limit,
            model=model,
            json_output=json_output,
        )
        return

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


def _process_mailbox(  # noqa: PLR0913 - mirrors the CLI options
    since: str | None,
    *,
    account: str,
    folder: str,
    limit: int | None,
    model: str | None,
    json_output: bool,
) -> None:
    since_dt: datetime | None = None
    if since is not None:
        try:
            since_dt = datetime.fromisoformat(since)
        except ValueError:
            typer.echo("--since must be an ISO-8601 instant", err=True)
            raise typer.Exit(code=2) from None
        if since_dt.tzinfo is None:
            since_dt = since_dt.replace(tzinfo=CLINIC_TZ)
    agent, account_record = build_agent_for_account(model, account)
    mailbox = None
    try:
        container = agent.container
        if account_record is None:
            typer.echo(f"unknown account: {account}", err=True)
            raise typer.Exit(code=1)
        mailbox = create_mailbox(
            account_record,
            container.settings,
            clock=container.clock,
            messages=container.messages,
            accounts=container.accounts,
            raw_store=container.raw,
        )
        mailbox.connect()
        ingestion = IngestionService(
            messages=container.messages,
            accounts=container.accounts,
            raw_store=container.raw,
            clock=container.clock,
        )
        report = ingestion.poll_once(
            mailbox,
            account_record.id,
            container.runner,
            IngestionSettings(
                max_message_bytes=container.settings.max_message_bytes,
                limit=limit or 100,
            ),
            folder=folder,
            since=since_dt,
        )
    except ChannelDisabled as error:
        typer.echo(f"mail channel disabled: {error}", err=True)
        raise typer.Exit(code=3) from error
    finally:
        if mailbox is not None:
            mailbox.close()
        agent.close()

    rows = _mailbox_rows(container, account, since_dt)
    if json_output:
        typer.echo(
            json.dumps(
                {
                    "emails": rows,
                    "report": {
                        "fetched": report.fetched,
                        "processed": report.processed,
                        "skipped": report.skipped,
                        "failed": report.failed,
                    },
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        render_process_table(Console(), rows)
    if report.failed:
        raise typer.Exit(code=1)


def _mailbox_rows(container: Any, account: str, since: datetime | None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for folder in ("Procesados", "Cuarentena", "Automaticos", "INBOX"):
        for message in container.messages.list_folder(account, folder, since=since, limit=1000):
            analysis = container.analyses.by_message_id(message.id)
            ticket = container.tickets.get(message.ticket_id) if message.ticket_id else None
            rows.append(
                {
                    "id": message.subject or message.id,
                    "category": message.category or (analysis.category if analysis else ""),
                    "intent": analysis.intent if analysis else "",
                    "outcome": message.status,
                    "ticket": ticket.number if ticket is not None else None,
                    "sla_due_at": (
                        ticket.sla_due_at.isoformat()
                        if ticket is not None and ticket.sla_due_at
                        else None
                    ),
                    "flags": [str(flag) for flag in (analysis.risk_flags if analysis else [])],
                    "message_id": message.id,
                    "draft_id": message.draft_id,
                    "run_id": "",
                }
            )
    return rows


__all__ = ["process_command"]
