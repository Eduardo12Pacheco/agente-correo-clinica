"""Tests for the OpenAI chat adapter using respx fixtures (D10/T10)."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import pytest

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.llm.openai import build_openai_chat_model
from clinic_email_agent.application.ports.llm import ChatMessage, ToolSpec
from clinic_email_agent.domain.errors import ExtraNotInstalled, LlmError

pytest.importorskip("langchain_openai")
httpx2 = pytest.importorskip("httpx2")

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "openai"
CANARY = "sk-test-canary-123456789012345"
URL = "https://api.openai.com/v1/chat/completions"

_received: list[dict[str, object]] = []


@pytest.fixture(autouse=True)
def _openai_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", CANARY)


def _settings(**overrides: object) -> AgentSettings:
    values: dict[str, object] = {
        "llm_provider": "openai",
        "openai_model": "gpt-4o-mini",
    }
    values.update(overrides)
    return AgentSettings(**values)


def _fixture(name: str) -> dict[str, object]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _model(handler: object) -> object:
    _received.clear()
    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    return build_openai_chat_model(_settings(), http_client=client)


def test_text_answer_and_usage() -> None:
    def handler(request: object) -> object:
        _received.append({"url": str(request.url), "body": json.loads(request.content)})  # type: ignore[attr-defined]
        return httpx2.Response(200, json=_fixture("text.json"))

    model = _model(handler)
    result = model.invoke([ChatMessage(role="user", content="¿Cuánto cuesta la limpieza?")])
    assert "40.00" in result.content
    assert result.usage.input_tokens == 12
    assert result.usage.output_tokens == 8
    assert result.model == "gpt-4o-mini"
    request = _received[0]["body"]
    assert request["model"] == "gpt-4o-mini"  # type: ignore[index]
    assert request["temperature"] == 0  # type: ignore[index]
    assert request["seed"] == 42  # type: ignore[index]
    assert CANARY not in json.dumps(request)


def test_tool_call_answer() -> None:
    def handler(_request: object) -> object:
        return httpx2.Response(200, json=_fixture("tool_call.json"))

    model = _model(handler)
    result = model.invoke(
        [ChatMessage(role="user", content="Precio")],
        tools=[
            ToolSpec(
                name="get_price",
                description="Price",
                parameters={"type": "object", "properties": {"service": {"type": "string"}}},
            )
        ],
    )
    assert [call.name for call in result.tool_calls] == ["get_price"]
    assert result.tool_calls[0].args == {"service": "LIM"}


def test_structured_json_schema_answer() -> None:
    def handler(request: object) -> object:
        _received.append({"url": str(request.url), "body": json.loads(request.content)})  # type: ignore[attr-defined]
        return httpx2.Response(200, json=_fixture("json_schema.json"))

    model = _model(handler)
    schema = {
        "title": "IntentClassification",
        "type": "object",
        "properties": {
            "intent": {"type": "string"},
            "language": {"type": "string"},
            "confidence": {"type": "number"},
            "needs_personal_data": {"type": "boolean"},
        },
        "required": ["intent", "language", "confidence", "needs_personal_data"],
        "additionalProperties": False,
    }
    result = model.invoke([ChatMessage(role="user", content="clasifica")], json_schema=schema)
    assert result.parsed == {
        "intent": "precios",
        "language": "es",
        "confidence": 0.9,
        "needs_personal_data": False,
    }
    sent = _received[0]["body"]
    assert sent["response_format"]["type"] == "json_schema"  # type: ignore[index]


def test_401_becomes_llm_error_without_the_key(caplog: pytest.LogCaptureFixture) -> None:
    def handler(_request: object) -> object:
        return httpx2.Response(401, json=_fixture("unauthorized.json"))

    model = _model(handler)
    with caplog.at_level(logging.DEBUG), pytest.raises(LlmError) as excinfo:
        model.invoke([ChatMessage(role="user", content="hola")])
    assert CANARY not in str(excinfo.value)
    assert CANARY not in repr(excinfo.value)
    assert all(CANARY not in record.getMessage() for record in caplog.records)


def test_429_is_retried_then_raises_llm_error() -> None:
    attempts: list[int] = []

    def handler(_request: object) -> object:
        attempts.append(1)
        return httpx2.Response(429, json=_fixture("rate_limited.json"))

    model = _model(handler)
    with pytest.raises(LlmError):
        model.invoke([ChatMessage(role="user", content="hola")])
    assert len(attempts) == 3


def test_missing_openai_extra_raises_extra_not_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "langchain_openai", None)
    with pytest.raises(ExtraNotInstalled) as excinfo:
        build_openai_chat_model(_settings())
    assert "pip install agente-correo-clinica[openai]" in str(excinfo.value)


def test_health_without_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    settings = AgentSettings(llm_provider="openai")
    model = build_openai_chat_model(settings)
    health = model.health()
    assert health.ok is False
    assert "OPENAI_API_KEY" in health.detail
