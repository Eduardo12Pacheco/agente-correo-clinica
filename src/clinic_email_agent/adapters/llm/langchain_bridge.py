"""Bridge between the application ``ChatModelPort`` and LangChain models (D9)."""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from typing import Any

import httpx
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)

from clinic_email_agent.application.ports.llm import (
    ChatMessage,
    ChatResult,
    ModelHealth,
    ToolCall,
    ToolSpec,
    Usage,
)
from clinic_email_agent.domain.errors import LlmError, LlmUnavailable
from clinic_email_agent.domain.policy.redaction import redact_text


def to_langchain_messages(messages: Sequence[ChatMessage]) -> list[BaseMessage]:
    """Convert provider-neutral messages into LangChain messages."""
    converted: list[BaseMessage] = []
    for message in messages:
        if message.role == "system":
            converted.append(SystemMessage(content=message.content))
        elif message.role == "user":
            converted.append(HumanMessage(content=message.content))
        elif message.role == "assistant":
            converted.append(
                AIMessage(
                    content=message.content,
                    tool_calls=[
                        {
                            "name": call.name,
                            "args": call.args,
                            "id": call.id,
                            "type": "tool_call",
                        }
                        for call in message.tool_calls
                    ],
                )
            )
        else:
            converted.append(
                ToolMessage(
                    content=message.content,
                    tool_call_id=message.tool_call_id or "",
                    name=message.name,
                )
            )
    return converted


def to_langchain_tools(tools: Sequence[ToolSpec]) -> list[dict[str, Any]]:
    """Convert tool specs into the OpenAI function dicts ``bind_tools`` accepts."""
    return [
        {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters,
            },
        }
        for tool in tools
    ]


def from_ai_message(message: BaseMessage, *, model: str, latency_ms: int) -> ChatResult:
    """Convert an ``AIMessage`` (or any message) into a ``ChatResult``."""
    content = message.content if isinstance(message.content, str) else str(message.content)
    tool_calls: list[ToolCall] = []
    if isinstance(message, AIMessage):
        for index, call in enumerate(message.tool_calls):
            args = call.get("args")
            tool_calls.append(
                ToolCall(
                    id=str(call.get("id") or f"call-{index}"),
                    name=str(call.get("name", "")),
                    args=args if isinstance(args, dict) else {},
                )
            )
    usage = Usage()
    metadata = getattr(message, "usage_metadata", None)
    if isinstance(metadata, dict):
        usage = Usage(
            input_tokens=int(metadata.get("input_tokens", 0) or 0),
            output_tokens=int(metadata.get("output_tokens", 0) or 0),
        )
    return ChatResult(
        content=content,
        tool_calls=tool_calls,
        usage=usage,
        model=model,
        latency_ms=latency_ms,
    )


def _is_timeout(error: BaseException) -> bool:
    return (
        isinstance(error, (TimeoutError, httpx.TimeoutException))
        or "timeout" in type(error).__name__.lower()
    )


class LangChainChatModel:
    """Adapt any ``BaseChatModel`` to the application port."""

    def __init__(
        self,
        base: BaseChatModel,
        *,
        provider: str,
        model: str,
        health_fn: Callable[[], ModelHealth] | None = None,
    ) -> None:
        self._base = base
        self._provider = provider
        self._model = model
        self._health_fn = health_fn

    @property
    def model(self) -> str:
        """Configured model name."""
        return self._model

    @property
    def provider(self) -> str:
        """Configured provider name."""
        return self._provider

    def invoke(
        self,
        messages: Sequence[ChatMessage],
        *,
        tools: Sequence[ToolSpec] = (),
        json_schema: dict[str, Any] | None = None,
    ) -> ChatResult:
        """Invoke the underlying model, converting messages, tools and errors."""
        started = time.perf_counter()
        try:
            lc_messages = to_langchain_messages(messages)
            if json_schema is not None:
                structured = self._base.with_structured_output(
                    json_schema, method="json_schema", include_raw=True
                )
                raw = structured.invoke(lc_messages)
                elapsed = int((time.perf_counter() - started) * 1000)
                return self._structured_result(raw, elapsed)
            runnable: Any = self._base
            if tools:
                runnable = self._base.bind_tools(to_langchain_tools(tools))
            ai_message = runnable.invoke(lc_messages)
            elapsed = int((time.perf_counter() - started) * 1000)
            return from_ai_message(ai_message, model=self._model, latency_ms=elapsed)
        except Exception as error:
            if isinstance(error, LlmError):
                raise
            detail = redact_text(str(error)) or type(error).__name__
            if _is_timeout(error):
                raise LlmUnavailable(f"{self._provider} timed out: {detail}") from error
            raise LlmError(f"{self._provider} failed: {detail}") from error

    def _structured_result(self, raw: Any, elapsed: int) -> ChatResult:
        parsed: dict[str, Any] | None = None
        parsing_error = None
        message: BaseMessage
        if isinstance(raw, dict):
            candidate = raw.get("raw")
            message = candidate if isinstance(candidate, BaseMessage) else AIMessage(content="")
            parsed = raw.get("parsed") if isinstance(raw.get("parsed"), dict) else None
            parsing_error = raw.get("parsing_error")
        elif isinstance(raw, BaseMessage):
            message = raw
        else:
            message = AIMessage(content=str(raw))
        result = from_ai_message(message, model=self._model, latency_ms=elapsed)
        if parsing_error is not None:
            return result
        return result.model_copy(update={"parsed": parsed})

    def health(self) -> ModelHealth:
        """Report provider health (default: the configured model is assumed available)."""
        if self._health_fn is not None:
            return self._health_fn()
        return ModelHealth(
            ok=True,
            detail=f"{self._provider} model {self._model}",
            model=self._model,
            provider=self._provider,
        )


__all__ = [
    "LangChainChatModel",
    "from_ai_message",
    "to_langchain_messages",
    "to_langchain_tools",
]
