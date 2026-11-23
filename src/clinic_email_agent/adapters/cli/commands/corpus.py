"""``clinic-mail corpus``: build, verify and list the deterministic corpus (S63)."""

from __future__ import annotations

import importlib.resources
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from clinic_email_agent.corpus.builder import (
    build_email,
    labels_mapping,
    render_labels,
    render_manifest,
    write_corpus,
)
from clinic_email_agent.corpus.specs_core import all_specs

corpus_app = typer.Typer(help="Build, verify and list the 94-email deterministic corpus.")
console = Console()


@corpus_app.command("build")
def build_command(
    out: str = typer.Option("corpus", "--out", help="Output directory for the corpus."),
) -> None:
    """Build ``corpus/eml``, ``labels.yaml`` and ``MANIFEST.sha256``."""
    count = write_corpus(Path(out))
    typer.echo(f"Built {count} emails into {out}")


def default_corpus_dir() -> Path:
    """Use the source checkout when present, else the corpus packaged in the wheel."""
    local = Path("corpus")
    if local.is_dir():
        return local
    resource = importlib.resources.files("clinic_email_agent") / "sample_data" / "corpus"
    return Path(str(resource))


@corpus_app.command("verify")
def verify_command(
    corpus_dir: str | None = typer.Option(None, "--dir", help="Corpus directory to verify."),
) -> None:
    """Rebuild in memory and compare every committed byte with the corpus."""
    root = Path(corpus_dir) if corpus_dir else default_corpus_dir()
    specs = all_specs()
    mismatched: list[str] = []
    eml_dir = root / "eml"
    expected_ids = {spec.id for spec in specs}
    on_disk_ids = {path.stem for path in eml_dir.glob("*.eml")} if eml_dir.exists() else set()
    for email_id in sorted(expected_ids ^ on_disk_ids):
        mismatched.append(f"{email_id} (missing or unexpected file)")
    rendered = {spec.id: build_email(spec) for spec in specs}
    for email_id, payload in rendered.items():
        path = eml_dir / f"{email_id}.eml"
        if not path.exists() or path.read_bytes() != payload:
            mismatched.append(email_id)
    labels = render_labels()
    if not (root / "labels.yaml").exists() or (root / "labels.yaml").read_bytes() != labels:
        mismatched.append("labels.yaml")
    manifest = render_manifest(rendered, labels)
    if (
        not (root / "MANIFEST.sha256").exists()
        or (root / "MANIFEST.sha256").read_bytes() != manifest
    ):
        mismatched.append("MANIFEST.sha256")
    if mismatched:
        typer.echo("Corpus mismatch:")
        for item in mismatched:
            typer.echo(f"  - {item}")
        raise typer.Exit(code=1)
    typer.echo(f"Corpus verified: {len(rendered)} emails")


@corpus_app.command("list")
def list_command() -> None:
    """Print the corpus table (id, category, intent and expected outcome)."""
    table = Table(title="Corpus")
    table.add_column("ID", style="bold")
    table.add_column("Category")
    table.add_column("Intent")
    table.add_column("Outcome")
    labels = labels_mapping()["emails"]
    for spec in all_specs():
        label = labels[spec.id]
        table.add_row(
            spec.id,
            str(label["category"]),
            str(label["intent"] or "-"),
            str(label["outcome"]),
        )
    console.print(table)


__all__ = ["corpus_app"]
