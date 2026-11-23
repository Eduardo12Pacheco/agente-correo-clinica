"""Chat model factory driven by ``AgentSettings`` (D9/D10)."""

from __future__ import annotations

import httpx

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.llm.fake import FakeChatModel, Script
from clinic_email_agent.adapters.llm.heuristic_brain import HeuristicBrain
from clinic_email_agent.adapters.llm.ollama import build_ollama_chat_model
from clinic_email_agent.adapters.llm.openai import build_openai_chat_model
from clinic_email_agent.application.ports.llm import ChatModelPort
from clinic_email_agent.domain.errors import LlmError


def build_chat_model(
    settings: AgentSettings,
    *,
    transport: httpx.BaseTransport | None = None,
    script: Script | dict[str, object] | None = None,
    fallback: ChatModelPort | None = None,
    http_client: object | None = None,
) -> ChatModelPort:
    """Build the configured chat adapter (Ollama by default, fake for tests)."""
    if settings.llm_provider == "ollama":
        return build_ollama_chat_model(settings, transport=transport)
    if settings.llm_provider == "openai":
        return build_openai_chat_model(settings, http_client=http_client)
    if settings.llm_provider == "fake":
        return FakeChatModel(script, fallback=fallback or HeuristicBrain())
    raise LlmError(f"unknown chat provider: {settings.llm_provider}")


__all__ = ["build_chat_model"]
