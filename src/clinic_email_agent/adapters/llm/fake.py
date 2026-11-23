"""Deterministic scripted chat model for tests, CI and evaluation (D9)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from clinic_email_agent.application.ports.llm import (
    ChatMessage,
    ChatResult,
    ModelHealth,
    ToolCall,
    ToolSpec,
    Usage,
)
from clinic_email_agent.domain.errors import LlmError

_STAGE_RE = re.compile(r"\[\[STAGE:(classify|draft)\]\]", re.IGNORECASE)
_MAX_ECHO_CHARS = 200
_Stage = Literal["classify", "draft"]


class ScriptExhausted(LlmError):
    """A strict script has no remaining turn that matches the prompt."""


class WhenSpec(BaseModel):
    """Conditions under which a scripted turn fires."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    stage: _Stage | None = None
    contains: str | None = None
    after_tool: bool | None = None
    nth: int | None = Field(default=None, ge=1)


class RawToolCall(BaseModel):
    """A tool call written in a YAML script (the id is generated)."""

    model_config = ConfigDict(extra="forbid")

    name: str
    args: dict[str, Any] = Field(default_factory=dict)


class RespondSpec(BaseModel):
    """A scripted answer."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    content: str = ""
    tool_calls: list[RawToolCall] = Field(default_factory=list)
    json_payload: dict[str, Any] | None = Field(default=None, alias="json")


class TurnSpec(BaseModel):
    """One ``when``/``respond`` pair."""

    model_config = ConfigDict(extra="forbid")

    when: WhenSpec = Field(default_factory=WhenSpec)
    respond: RespondSpec = Field(default_factory=RespondSpec)


class Script(BaseModel):
    """A validated YAML/JSON fake-model script."""

    model_config = ConfigDict(extra="forbid")

    name: str = "unnamed"
    strict: bool = False
    turns: list[TurnSpec]

    @field_validator("turns")
    @classmethod
    def _at_least_one_turn(cls, turns: list[TurnSpec]) -> list[TurnSpec]:
        if not turns:
            raise ValueError("a fake-model script needs at least one turn")
        return turns


def load_script(path: Path | str) -> Script:
    """Read and validate a YAML script from disk."""
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise LlmError(f"cannot read fake-model script: {error}") from error
    if not isinstance(raw, dict):
        raise LlmError("fake-model script must be a mapping")
    return Script.model_validate(raw)


def _stage_of(texts: Sequence[str]) -> _Stage | None:
    for text in texts:
        match = _STAGE_RE.search(text)
        if match:
            return "classify" if match.group(1).lower() == "classify" else "draft"
    return None


def _last_content(messages: Sequence[ChatMessage]) -> str:
    for message in reversed(messages):
        if message.role != "system":
            return message.content
    return ""


def _prompt_text(messages: Sequence[ChatMessage]) -> str:
    return "\n".join(message.content for message in messages)


class FakeChatModel:
    """Script engine of D9 with an optional fallback model.

    A script is consumed turn by turn: the first unconsumed turn whose
    ``when`` conditions match is used.  Without a matching turn the optional
    ``fallback`` is called; with no fallback a strict script raises
    ``ScriptExhausted`` and a non-strict script echoes the prompt.
    """

    def __init__(
        self,
        script: Script | dict[str, Any] | None = None,
        *,
        strict: bool | None = None,
        fallback: Any | None = None,
    ) -> None:
        self._script = Script.model_validate(script) if isinstance(script, dict) else script
        self._strict_override = strict
        self._fallback = fallback
        self._consumed: set[int] = set()
        self._stage_calls: dict[str | None, int] = {}
        self._total_calls = 0
        self.calls: list[dict[str, Any]] = []

    @property
    def script(self) -> Script | None:
        return self._script

    @property
    def model(self) -> str:
        return "fake"

    @property
    def provider(self) -> str:
        return "fake"

    def invoke(
        self,
        messages: Sequence[ChatMessage],
        *,
        tools: Sequence[ToolSpec] = (),
        json_schema: dict[str, Any] | None = None,
    ) -> ChatResult:
        prompt = _prompt_text(messages)
        stage = _stage_of([message.content for message in messages])
        self._total_calls += 1
        self._stage_calls[stage] = self._stage_calls.get(stage, 0) + 1
        self.calls.append(
            {
                "messages": list(messages),
                "tools": [tool.name for tool in tools],
                "json_schema": json_schema,
                "stage": stage,
            }
        )
        if self._script is not None:
            index = self._match(stage, messages)
            if index is not None:
                self._consumed.add(index)
                return self._render(self._script.turns[index].respond, prompt)
            strict = (
                self._strict_override if self._strict_override is not None else self._script.strict
            )
            if strict and self._fallback is None:
                raise ScriptExhausted(
                    f"fake-model script {self._script.name!r} has no matching turn"
                )
        if self._fallback is not None:
            result: ChatResult = self._fallback.invoke(
                messages, tools=tools, json_schema=json_schema
            )
            return result
        return ChatResult(
            content=_last_content(messages)[:_MAX_ECHO_CHARS],
            usage=Usage(input_tokens=len(prompt) // 4, output_tokens=0),
            model=self.model,
        )

    def _match(self, stage: _Stage | None, messages: Sequence[ChatMessage]) -> int | None:
        if self._script is None:
            return None
        last_is_tool = bool(messages) and messages[-1].role == "tool"
        lowered = _last_content(messages).lower()
        for index, turn in enumerate(self._script.turns):
            if index in self._consumed:
                continue
            when = turn.when
            if when.stage is not None and when.stage != stage:
                continue
            if when.contains is not None and when.contains.lower() not in lowered:
                continue
            if when.after_tool is not None and when.after_tool != last_is_tool:
                continue
            if when.nth is not None:
                counter = (
                    self._stage_calls.get(stage, 0) if when.stage is not None else self._total_calls
                )
                if counter != when.nth:
                    continue
            return index
        return None

    def _render(self, respond: RespondSpec, prompt: str) -> ChatResult:
        tool_calls = [
            ToolCall(id=f"call-{self._total_calls}-{index}", name=call.name, args=call.args)
            for index, call in enumerate(respond.tool_calls)
        ]
        return ChatResult(
            content=respond.content,
            tool_calls=tool_calls,
            usage=Usage(input_tokens=len(prompt) // 4, output_tokens=len(respond.content) // 4),
            model=self.model,
            parsed=respond.json_payload,
        )

    def health(self) -> ModelHealth:
        detail = "scripted fake model"
        if self._script is not None:
            detail = f"scripted fake model {self._script.name!r}"
        return ModelHealth(ok=True, detail=detail, model=self.model, provider=self.provider)


__all__ = [
    "FakeChatModel",
    "RespondSpec",
    "Script",
    "ScriptExhausted",
    "TurnSpec",
    "WhenSpec",
    "load_script",
]
