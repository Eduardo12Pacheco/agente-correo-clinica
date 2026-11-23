"""``clinic-mail serve``: API + UI in one long-running process (S49, T16)."""

from __future__ import annotations

import sys
from typing import Literal

import typer
import uvicorn

from clinic_email_agent import __version__
from clinic_email_agent.adapters.api.app import create_app
from clinic_email_agent.adapters.api.auth import AuthManager
from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.container import build_container
from clinic_email_agent.adapters.observability.logging import configure_logging

ModelChoice = Literal["fake", "ollama", "openai"]


def _ensure_admin(settings: AgentSettings, auth: AuthManager) -> None:
    if auth.has_users():
        return
    configured = settings.admin_password
    password = configured.get_secret_value() if configured is not None else ""
    if not password:
        if not sys.stdin.isatty():
            typer.echo(
                "error: no local users exist and CLINIC_ADMIN_PASSWORD is not set",
                err=True,
            )
            raise typer.Exit(3)
        password = typer.prompt("First run: choose the admin password", hide_input=True)
    if len(password) < 8:
        typer.echo("error: the admin password must have at least 8 characters", err=True)
        raise typer.Exit(2)
    if auth.ensure_admin(password):
        typer.echo("created local admin user (password stored as argon2id hash)")


def serve_command(
    host: str = typer.Option(None, help="Bind address; defaults to CLINIC_API_HOST (127.0.0.1)."),
    port: int = typer.Option(None, help="TCP port; defaults to CLINIC_API_PORT (23000)."),
    model: ModelChoice | None = typer.Option(None, help="Override the chat model provider."),
    no_ui: bool = typer.Option(False, help="Serve only /api/v1 (no SPA fallback)."),
) -> None:
    """Serve REST + SSE API and the built web console."""
    settings = AgentSettings()
    if model is not None:
        settings.llm_provider = model
        if model == "fake":
            settings.embed_provider = "fake"
    configure_logging(settings, mode="json")
    container = build_container(settings)
    auth = AuthManager(users=container.users, sessions=container.sessions, clock=container.clock)
    _ensure_admin(settings, auth)
    app = create_app(container, mount_ui=not no_ui)
    address = host or settings.api_host
    port_number = port or settings.api_port
    typer.echo(f"clinic-mail {__version__} listening on http://{address}:{port_number}")
    try:
        uvicorn.run(
            app,
            host=host or settings.api_host,
            port=port or settings.api_port,
            log_config=None,
            workers=1,
        )
    finally:
        container.close()


__all__ = ["serve_command"]
