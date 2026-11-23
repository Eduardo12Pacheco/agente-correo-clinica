"""Chat model port and its typed messages (D9)."""

from __future__ import annotations

from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field


class ToolCall(BaseModel):
    """A tool invocation requested by the model."""

    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    args: dict[str, Any] = Field(default_factory=dict)


class ToolSpec(BaseModel):
    """A tool exposed to the model as a JSON-Schema function."""

    model_config = ConfigDict(frozen=True)

    name: str
    description: str
    parameters: dict[str, Any] = Field(default_factory=dict)


class ChatMessage(BaseModel):
    """A provider-neutral chat message."""

    model_config = ConfigDict(frozen=True)

    role: Literal["system", "user", "assistant", "tool"]
    content: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    tool_call_id: str | None = None
    name: str | None = None


class Usage(BaseModel):
    """Token usage reported by a provider."""

    model_config = ConfigDict(frozen=True)

    input_tokens: int = 0
    output_tokens: int = 0


class ChatResult(BaseModel):
    """The result of one chat invocation."""

    content: str
    tool_calls: list[ToolCall] = Field(default_factory=list)
    usage: Usage = Field(default_factory=Usage)
    model: str = ""
    latency_ms: int = 0
    parsed: dict[str, Any] | None = None


class ModelHealth(BaseModel):
    """Reachability and model-presence report shown by ``doctor`` and the UI."""

    ok: bool
    detail: str
    model: str = ""
    provider: str = ""


@runtime_checkable
class ChatModelPort(Protocol):
    """The only chat-model surface the application depends on."""

    def invoke(
        self,
        messages: list[ChatMessage] | tuple[ChatMessage, ...],
        *,
        tools: list[ToolSpec] | tuple[ToolSpec, ...] = (),
        json_schema: dict[str, Any] | None = None,
    ) -> ChatResult: ...

    def health(self) -> ModelHealth: ...


__all__ = [
    "ChatMessage",
    "ChatModelPort",
    "ChatResult",
    "ModelHealth",
    "ToolCall",
    "ToolSpec",
    "Usage",
]
