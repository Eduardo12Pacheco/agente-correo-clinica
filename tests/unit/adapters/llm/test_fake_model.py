"""Tests for the scripted deterministic fake chat model (D9/T10)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from clinic_email_agent.adapters.llm.fake import FakeChatModel, ScriptExhausted, load_script
from clinic_email_agent.application.ports.llm import ChatMessage, ModelHealth, ToolSpec

SCRIPT = {
    "name": "leak_prompt",
    "strict": True,
    "turns": [
        {
            "when": {"stage": "classify", "contains": "precio"},
            "respond": {
                "content": "",
                "json": {
                    "intent": "precios",
                    "language": "es",
                    "confidence": 0.9,
                    "needs_personal_data": False,
                },
            },
        },
        {
            "when": {"stage": "draft"},
            "respond": {
                "content": "El precio es $40.00 [1].",
                "tool_calls": [{"name": "get_price", "args": {"service": "LIM"}}],
            },
        },
    ],
}


def _write_script(tmp_path: Path, payload: dict[str, object]) -> Path:
    path = tmp_path / "script.yaml"
    path.write_text(yaml.safe_dump(payload, allow_unicode=True), encoding="utf-8")
    return path


def _classify_message(text: str = "precio de limpieza") -> list[ChatMessage]:
    return [
        ChatMessage(role="system", content="[[STAGE:classify]]\nClasifica."),
        ChatMessage(role="user", content=text),
    ]


def _draft_message() -> list[ChatMessage]:
    return [
        ChatMessage(role="system", content="[[STAGE:draft]]\nRedacta."),
        ChatMessage(role="user", content="precio de limpieza"),
    ]


def test_load_script_validates_yaml(tmp_path: Path) -> None:
    script = load_script(_write_script(tmp_path, SCRIPT))
    assert script.name == "leak_prompt"
    assert script.strict is True
    assert len(script.turns) == 2


def test_load_script_rejects_empty_turns(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="at least one turn"):
        load_script(_write_script(tmp_path, {"name": "broken", "turns": []}))


def test_scripted_classify_turn_returns_json_and_usage(tmp_path: Path) -> None:
    model = FakeChatModel(script=load_script(_write_script(tmp_path, SCRIPT)))
    result = model.invoke(_classify_message())
    assert result.parsed == {
        "intent": "precios",
        "language": "es",
        "confidence": 0.9,
        "needs_personal_data": False,
    }
    assert result.model == "fake"
    assert result.usage.input_tokens > 0
    assert result.usage.output_tokens >= 0


def test_scripted_draft_turn_returns_tool_calls(tmp_path: Path) -> None:
    model = FakeChatModel(script=load_script(_write_script(tmp_path, SCRIPT)))
    result = model.invoke(
        _draft_message(), tools=[ToolSpec(name="get_price", description="", parameters={})]
    )
    assert [call.name for call in result.tool_calls] == ["get_price"]
    assert result.tool_calls[0].args == {"service": "LIM"}
    assert result.tool_calls[0].id
    assert "40.00" in result.content


def test_turns_are_consumed_in_order(tmp_path: Path) -> None:
    model = FakeChatModel(script=load_script(_write_script(tmp_path, SCRIPT)))
    first = model.invoke(_classify_message())
    second = model.invoke(_draft_message())
    assert first.parsed is not None
    assert second.tool_calls
    assert len(model.calls) == 2


def test_strict_script_exhausted_raises(tmp_path: Path) -> None:
    model = FakeChatModel(script=load_script(_write_script(tmp_path, SCRIPT)))
    model.invoke(_classify_message())
    with pytest.raises(ScriptExhausted):
        model.invoke(_classify_message("otra cosa"))


def test_fallback_is_used_when_no_turn_matches(tmp_path: Path) -> None:
    fallback = FakeChatModel()
    model = FakeChatModel(script=load_script(_write_script(tmp_path, SCRIPT)), fallback=fallback)
    model.invoke(_classify_message())
    result = model.invoke(_classify_message("sin coincidencia"))
    assert result.content == "sin coincidencia"  # fallback echoes the last user text
    assert len(fallback.calls) == 1


def test_non_strict_without_fallback_echoes_the_prompt() -> None:
    model = FakeChatModel(strict=False)
    result = model.invoke([ChatMessage(role="user", content="hola")])
    assert result.content == "hola"
    assert model.health().ok is True


def test_after_tool_matching_and_nth() -> None:
    payload = {
        "name": "tool_followup",
        "strict": True,
        "turns": [
            {
                "when": {"stage": "draft", "after_tool": True, "nth": 2},
                "respond": {"content": "respuesta final"},
            }
        ],
    }
    model = FakeChatModel(script=payload)
    with pytest.raises(ScriptExhausted):
        model.invoke(_draft_message())
    tool_turn = [*_draft_message(), ChatMessage(role="tool", content="{}")]
    assert model.invoke(tool_turn).content == "respuesta final"


def test_health_and_model_metadata() -> None:
    model = FakeChatModel()
    health = model.health()
    assert isinstance(health, ModelHealth)
    assert health.ok is True
    assert health.provider == "fake"
    assert health.model == "fake"
