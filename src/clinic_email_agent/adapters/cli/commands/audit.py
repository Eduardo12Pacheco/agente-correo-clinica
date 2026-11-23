"""``clinic-mail audit``: hash-chain verification, export and tail (S46, T14)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import typer
from rich.console import Console

from clinic_email_agent.adapters.cli.commands._shared import build_agent
from clinic_email_agent.adapters.cli.render import render_audit_table, render_chain

audit_app = typer.Typer(help="Verify, export or tail the hash-chained audit log.")


@audit_app.command("verify")
def verify_command() -> None:
    """Recompute the chain and exit 1 when it is broken."""
    agent = build_agent()
    try:
        status = agent.verify_audit()
    finally:
        agent.close()
    render_chain(Console(), status)
    if not status.ok:
        raise typer.Exit(code=1)


@audit_app.command("tail")
def tail_command(
    lines: int = typer.Option(20, "-n", "--lines", min=1, help="Number of events."),
) -> None:
    """Print the last audit events."""
    agent = build_agent()
    try:
        rows = agent.container.audit.tail(limit=lines)
    finally:
        agent.close()
    render_audit_table(Console(), rows)


@audit_app.command("export")
def export_command(
    csv_file: Path = typer.Option(  # noqa: B008 - Typer option in a default
        ..., "--csv", metavar="FILE", help="Destination CSV file."
    ),
) -> None:
    """Export the whole audit log to CSV."""
    agent = build_agent()
    try:
        rows = agent.container.audit.tail(limit=1_000_000)
    finally:
        agent.close()
    csv_file.parent.mkdir(parents=True, exist_ok=True)
    with csv_file.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "seq",
                "ts",
                "actor",
                "event",
                "subject_type",
                "subject_id",
                "payload",
                "prev_hash",
                "hash",
            ]
        )
        for row in rows:
            writer.writerow(
                [
                    row.seq,
                    row.ts.isoformat(),
                    row.actor,
                    row.event,
                    row.subject_type,
                    row.subject_id,
                    json.dumps(row.payload, ensure_ascii=False, sort_keys=True),
                    row.prev_hash,
                    row.hash,
                ]
            )
    typer.echo(f"Exported {len(rows)} audit events to {csv_file}")


__all__ = ["audit_app"]
