"""Shared helpers for the CLI commands (T14)."""

from __future__ import annotations

import typer

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.mail.factory import create_sender
from clinic_email_agent.application.agent import ClinicMailAgent, create_agent
from clinic_email_agent.application.ports.repositories import AccountRecord

_PROVIDERS = frozenset({"fake", "ollama", "openai"})


def resolve_model(model: str | None) -> str:
    """Validate ``--model`` and return the effective provider."""
    if model is None:
        return AgentSettings().llm_provider
    if model not in _PROVIDERS:
        raise typer.BadParameter("model must be fake, ollama or openai")
    return model


def build_agent(model: str | None = None) -> ClinicMailAgent:
    """Build the SDK facade with the requested model provider."""
    return create_agent(_settings_for(model))


def _settings_for(model: str | None) -> AgentSettings:
    provider = resolve_model(model)
    settings = AgentSettings()
    updates: dict[str, object] = {"llm_provider": provider}
    if provider == "fake" and settings.embed_provider != "fake":
        # The fake demo must never try to reach Ollama for embeddings.
        updates["embed_provider"] = "fake"
    return settings.model_copy(update=updates)


def build_agent_for_account(
    model: str | None, account_id: str
) -> tuple[ClinicMailAgent, AccountRecord | None]:
    """Build the agent with the account sender when the account is real (T15)."""
    agent = build_agent(model)
    account = agent.container.accounts.get(account_id)
    if account is None or account.kind != "imap":
        return agent, account
    container = agent.container
    sender = create_sender(
        account,
        container.settings,
        clock=container.clock,
        messages=container.messages,
        accounts=container.accounts,
        raw_store=container.raw,
    )
    settings = container.settings
    agent.close()
    real_agent = create_agent(settings, sender=sender)
    return real_agent, account


__all__ = ["build_agent", "build_agent_for_account", "resolve_model"]
