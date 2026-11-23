"""Tests for the Ollama chat adapter (D10/T10)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.llm.ollama import OllamaChatModel, build_ollama_chat_model
from clinic_email_agent.application.ports.llm import ChatMessage, ToolSpec
from clinic_email_agent.domain.errors import LlmError

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "ollama"


def _settings(**overrides: object) -> AgentSettings:
    values: dict[str, object] = {
        "llm_provider": "ollama",
        "llm_model": "qwen2.5:7b-instruct",
        "ollama_url": "http://127.0.0.1:11434",
    }
    values.update(overrides)
    return AgentSettings(**values)


def test_factory_builds_a_real_chatollama_and_sends_d10_options() -> None:
    body = json.loads((FIXTURES / "chat_tool_call.json").read_text(encoding="utf-8"))
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=body)

    model = build_ollama_chat_model(_settings(), transport=httpx.MockTransport(handler))
    assert isinstance(model, OllamaChatModel)
    result = model.invoke(
        [ChatMessage(role="user", content="¿Cuánto cuesta la limpieza?")],
        tools=[ToolSpec(name="get_price", description="Price", parameters={"type": "object"})],
    )
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].name == "get_price"
    assert result.tool_calls[0].args == {"service": "LIM"}
    assert seen["url"] == "http://127.0.0.1:11434/api/chat"
    sent = seen["body"]
    assert isinstance(sent, dict)
    assert sent["model"] == "qwen2.5:7b-instruct"
    assert sent["options"] == {"num_ctx": 8192, "num_predict": 1024, "temperature": 0.0, "seed": 42}
    assert sent["tools"][0]["function"]["name"] == "get_price"


def test_health_reports_model_present() -> None:
    tags = (FIXTURES / "tags.json").read_text(encoding="utf-8")

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "http://127.0.0.1:11434/api/tags"
        return httpx.Response(200, content=tags, headers={"content-type": "application/json"})

    model = build_ollama_chat_model(_settings(), transport=httpx.MockTransport(handler))
    health = model.health()
    assert health.ok is True
    assert health.provider == "ollama"
    assert "qwen2.5:7b-instruct" in health.detail


def test_health_reports_actionable_missing_model() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"models": [{"name": "bge-m3:latest"}]})

    model = build_ollama_chat_model(_settings(), transport=httpx.MockTransport(handler))
    health = model.health()
    assert health.ok is False
    assert health.detail == (
        'Model not pulled: run "docker exec ollama-agentes ollama pull qwen2.5:7b-instruct"'
    )


def test_health_reports_unreachable_ollama() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    model = build_ollama_chat_model(_settings(), transport=httpx.MockTransport(handler))
    health = model.health()
    assert health.ok is False
    assert "not reachable" in health.detail.lower()


def test_factory_uses_configured_model_and_url() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200, json={"message": {"role": "assistant", "content": "ok"}, "done": True}
        )

    model = build_ollama_chat_model(
        _settings(llm_model="qwen2.5:3b", ollama_url="http://127.0.0.1:11500"),
        transport=httpx.MockTransport(handler),
    )
    result = model.invoke([ChatMessage(role="user", content="hola")])
    assert result.content == "ok"
    assert seen["url"] == "http://127.0.0.1:11500/api/chat"
    assert seen["body"]["model"] == "qwen2.5:3b"  # type: ignore[index]


def test_invalid_json_from_provider_becomes_llm_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"nonsense": True})

    model = build_ollama_chat_model(_settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(LlmError):
        model.invoke([ChatMessage(role="user", content="hola")])
