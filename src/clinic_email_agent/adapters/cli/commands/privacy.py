"""``clinic-mail privacy``: LOPDP erasure from the terminal (S39, T25)."""

from __future__ import annotations

import typer

from clinic_email_agent.adapters.cli.commands._shared import build_agent

privacy_app = typer.Typer(help="Fulfil LOPDP privacy duties for a patient.")


@privacy_app.command("erase")
def erase_command(
    patient_id: str = typer.Argument(..., help="Patient id to anonymise, e.g. P0007."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt."),
) -> None:
    """Anonymise P1-P3, delete the patient's raw mail and keep the audit chain."""
    if not yes:
        typer.confirm(
            f"Erase all personal data for patient {patient_id}? This cannot be undone.",
            default=False,
            abort=True,
        )
    agent = build_agent()
    try:
        if agent.container.patients.by_id(patient_id) is None:
            typer.echo(f"patient not found: {patient_id}", err=True)
            raise typer.Exit(code=1)
        result = agent.container.privacy.erase(patient_id)
        status = agent.verify_audit()
    finally:
        agent.close()
    typer.echo(
        f"Erased {result.patient_id}: {result.messages_anonymised} messages anonymised, "
        f"{result.raw_files_deleted} raw files deleted; audit chain "
        f"{'intact' if status.ok else 'broken'}."
    )
    if not status.ok:
        raise typer.Exit(code=1)


__all__ = ["privacy_app"]
