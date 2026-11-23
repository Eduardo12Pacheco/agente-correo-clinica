"""``clinic-mail ui``: build the React console into the package static directory."""

from __future__ import annotations

import subprocess
from pathlib import Path

import typer

_REPO_ROOT = Path(__file__).resolve().parents[5]

ui_app = typer.Typer(
    name="ui",
    help="Build the web console served by ``clinic-mail serve``.",
    no_args_is_help=True,
)


def ui_dir() -> Path:
    """Return the Vite project directory."""
    return _REPO_ROOT / "ui"


@ui_app.command("build")
def ui_build(
    install: bool = typer.Option(
        True, "--install/--no-install", help="Install the lockfile dependencies first."
    ),
) -> None:
    """Build the SPA into ``src/clinic_email_agent/web/static``."""
    project = ui_dir()
    if not (project / "package.json").is_file():
        typer.echo(f"UI project not found: {project}", err=True)
        raise typer.Exit(code=1)
    commands: list[list[str]] = []
    if install:
        commands.append(["pnpm", "-C", "ui", "install", "--frozen-lockfile"])
    commands.append(["pnpm", "-C", "ui", "build"])
    for command in commands:
        typer.echo("$ " + " ".join(command))
        result = subprocess.run(command, cwd=_REPO_ROOT, check=False)
        if result.returncode != 0:
            typer.echo(f"UI build failed with exit code {result.returncode}", err=True)
            raise typer.Exit(code=result.returncode)
    typer.echo("UI built into src/clinic_email_agent/web/static")


__all__ = ["ui_app"]
