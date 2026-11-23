"""Embedding adapter factory driven by ``AgentSettings`` (D11)."""

from __future__ import annotations

import httpx

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.embeddings.fake import FakeEmbeddings
from clinic_email_agent.adapters.embeddings.ollama import OllamaEmbeddings
from clinic_email_agent.adapters.embeddings.openai import OpenAIEmbeddings
from clinic_email_agent.application.ports.embeddings import EmbeddingPort
from clinic_email_agent.domain.errors import LlmError


def build_embeddings(
    settings: AgentSettings, *, transport: httpx.BaseTransport | None = None
) -> EmbeddingPort:
    """Build the configured embedding adapter."""
    if settings.embed_provider == "fake":
        return FakeEmbeddings()
    if settings.embed_provider == "ollama":
        return OllamaEmbeddings(
            model=settings.embed_model,
            base_url=settings.ollama_url,
            transport=transport,
        )
    if settings.embed_provider == "openai":
        key = settings.openai_api_key.get_secret_value() if settings.openai_api_key else None
        base_url = (
            f"{settings.openai_base_url.rstrip('/')}/embeddings"
            if settings.openai_base_url
            else "https://api.openai.com/v1/embeddings"
        )
        return OpenAIEmbeddings(
            model=settings.openai_embed_model, api_key=key, base_url=base_url, transport=transport
        )
    raise LlmError(f"unknown embedding provider: {settings.embed_provider}")


__all__ = ["build_embeddings"]
