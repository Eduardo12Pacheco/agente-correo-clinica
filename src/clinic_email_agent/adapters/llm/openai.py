"""OpenAI chat adapter, imported lazily behind the ``[openai]`` extra (D10)."""

from __future__ import annotations

from typing import Any

from pydantic import SecretStr

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.llm.langchain_bridge import LangChainChatModel
from clinic_email_agent.application.ports.llm import ModelHealth
from clinic_email_agent.domain.errors import ExtraNotInstalled, LlmError

_EXTRA_HINT = "pip install agente-correo-clinica[openai]"


class OpenAIChatModel(LangChainChatModel):
    """``ChatOpenAI`` wrapper that also works without a configured key (for health)."""

    def __init__(self, base: Any, *, model: str, key_configured: bool) -> None:
        self._key_configured = key_configured
        self._base = base
        self._provider = "openai"
        self._model = model
        self._health_fn = self._health

    def _health(self) -> ModelHealth:
        if not self._key_configured:
            return ModelHealth(
                ok=False,
                detail="OPENAI_API_KEY is not configured; the OpenAI provider cannot be used.",
                model=self.model,
                provider="openai",
            )
        return ModelHealth(
            ok=True,
            detail="OPENAI_API_KEY is configured (not probed by doctor).",
            model=self.model,
            provider="openai",
        )

    def invoke(self, messages: Any, *, tools: Any = (), json_schema: Any = None) -> Any:
        if self._base is None:
            raise LlmError("OPENAI_API_KEY is not configured")
        return super().invoke(messages, tools=tools, json_schema=json_schema)


def _load_chat_openai() -> Any:
    try:
        from langchain_openai import ChatOpenAI  # noqa: PLC0415 - optional extra
    except ImportError as error:
        raise ExtraNotInstalled(
            f"the OpenAI provider needs the optional extra: {_EXTRA_HINT}"
        ) from error
    return ChatOpenAI


def build_openai_chat_model(
    settings: AgentSettings, *, http_client: Any | None = None
) -> OpenAIChatModel:
    """Build ``ChatOpenAI`` with the key read from ``OPENAI_API_KEY`` only."""
    secret = settings.openai_api_key
    if secret is None:
        return OpenAIChatModel(None, model=settings.openai_model, key_configured=False)
    chat_openai = _load_chat_openai()
    kwargs: dict[str, Any] = {
        "model": settings.openai_model,
        "api_key": SecretStr(secret.get_secret_value()),
        "temperature": 0,
        "seed": 42,
        "max_retries": 2,
        "timeout": 60,
    }
    if settings.openai_base_url:
        kwargs["base_url"] = settings.openai_base_url
    if http_client is not None:
        kwargs["http_client"] = http_client
    try:
        base = chat_openai(**kwargs)
    except Exception as error:
        raise LlmError(f"openai configuration failed: {error}") from error
    return OpenAIChatModel(base, model=settings.openai_model, key_configured=True)


__all__ = ["OpenAIChatModel", "build_openai_chat_model"]
