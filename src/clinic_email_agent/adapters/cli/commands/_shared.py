"""Shared helpers for the CLI commands (T14)."""

from __future__ import annotations

import typer

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.application.agent import ClinicMailAgent, create_agent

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
    provider = resolve_model(model)
    settings = AgentSettings()
    updates: dict[str, object] = {"llm_provider": provider}
    if provider == "fake" and settings.embed_provider != "fake":
        # The fake demo must never try to reach Ollama for embeddings.
        updates["embed_provider"] = "fake"
    return create_agent(settings.model_copy(update=updates))


__all__ = ["build_agent", "resolve_model"]
