"""Ollama chat adapter (D10)."""

from __future__ import annotations

from typing import Any

import httpx
from langchain_ollama import ChatOllama

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.llm.langchain_bridge import LangChainChatModel
from clinic_email_agent.application.ports.llm import ModelHealth
from clinic_email_agent.domain.errors import LlmError
from clinic_email_agent.domain.policy.redaction import redact_text

_OLLAMA_TIMEOUT_S = 120.0
_HEALTH_TIMEOUT_S = 5.0


class OllamaChatModel(LangChainChatModel):
    """``ChatOllama`` bound to the shared local Ollama server."""

    def __init__(
        self,
        base: ChatOllama,
        *,
        model: str,
        ollama_url: str,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        super().__init__(base, provider="ollama", model=model, health_fn=self._health)
        self._ollama_url = ollama_url.rstrip("/")
        self._transport = transport

    def _health(self) -> ModelHealth:
        url = f"{self._ollama_url}/api/tags"
        try:
            with httpx.Client(timeout=_HEALTH_TIMEOUT_S, transport=self._transport) as client:
                response = client.get(url)
            response.raise_for_status()
            payload = response.json()
            names = [
                str(entry.get("name", ""))
                for entry in payload.get("models", [])
                if isinstance(entry, dict)
            ]
        except Exception as error:
            detail = redact_text(str(error)) or type(error).__name__
            return ModelHealth(
                ok=False,
                detail=f"Ollama not reachable at {self._ollama_url}: {detail}",
                model=self.model,
                provider="ollama",
            )
        if self.model not in names and f"{self.model}:latest" not in names:
            return ModelHealth(
                ok=False,
                detail=(
                    f'Model not pulled: run "docker exec ollama-agentes ollama pull {self.model}"'
                ),
                model=self.model,
                provider="ollama",
            )
        return ModelHealth(
            ok=True,
            detail=f"Ollama at {self._ollama_url} has {self.model}",
            model=self.model,
            provider="ollama",
        )


def build_ollama_chat_model(
    settings: AgentSettings, *, transport: httpx.BaseTransport | None = None
) -> OllamaChatModel:
    """Build the default local chat model (``qwen2.5:7b-instruct`` by default)."""
    client_kwargs: dict[str, Any] = {"timeout": _OLLAMA_TIMEOUT_S}
    if transport is not None:
        client_kwargs["transport"] = transport
    try:
        base = ChatOllama(
            model=settings.llm_model,
            base_url=settings.ollama_url,
            temperature=0,
            seed=42,
            num_ctx=8192,
            num_predict=1024,
            client_kwargs=client_kwargs,
        )
    except Exception as error:
        raise LlmError(f"ollama configuration failed: {redact_text(str(error))}") from error
    return OllamaChatModel(
        base, model=settings.llm_model, ollama_url=settings.ollama_url, transport=transport
    )


__all__ = ["OllamaChatModel", "build_ollama_chat_model"]
