"""Tests for the LangChain bridge (D9/T10)."""

from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from clinic_email_agent.adapters.llm.langchain_bridge import (
    LangChainChatModel,
    from_ai_message,
    to_langchain_messages,
    to_langchain_tools,
)
from clinic_email_agent.application.ports.llm import (
    ChatMessage,
    ChatResult,
    ToolCall,
    ToolSpec,
)
from clinic_email_agent.domain.errors import LlmError, LlmUnavailable
from tests.support.lc_fake import LcFakeChatModel


def _messages() -> list[ChatMessage]:
    return [
        ChatMessage(role="system", content="Eres recepción."),
        ChatMessage(role="user", content="¿Precio de limpieza?"),
        ChatMessage(
            role="assistant",
            tool_calls=[ToolCall(id="c1", name="get_price", args={"service": "LIM"})],
        ),
        ChatMessage(
            role="tool", content='{"price_usd": 40.0}', tool_call_id="c1", name="get_price"
        ),
    ]


def test_converts_every_message_role() -> None:
    system, user, assistant, tool = to_langchain_messages(_messages())
    assert isinstance(system, SystemMessage)
    assert system.content == "Eres recepción."
    assert isinstance(user, HumanMessage)
    assert isinstance(assistant, AIMessage)
    assert assistant.tool_calls == [
        {"name": "get_price", "args": {"service": "LIM"}, "id": "c1", "type": "tool_call"}
    ]
    assert isinstance(tool, ToolMessage)
    assert tool.tool_call_id == "c1"
    assert tool.name == "get_price"


def test_converts_tool_specs_to_openai_functions() -> None:
    specs = [
        ToolSpec(
            name="get_price",
            description="Return the price of a service.",
            parameters={"type": "object", "properties": {"service": {"type": "string"}}},
        )
    ]
    assert to_langchain_tools(specs) == [
        {
            "type": "function",
            "function": {
                "name": "get_price",
                "description": "Return the price of a service.",
                "parameters": {"type": "object", "properties": {"service": {"type": "string"}}},
            },
        }
    ]


def test_invoke_passes_messages_and_tools_to_the_model() -> None:
    fake = LcFakeChatModel(
        texts=[""],
        tool_calls=[
            {"name": "get_price", "args": {"service": "LIM"}, "id": "c1", "type": "tool_call"}
        ],
    )
    model = LangChainChatModel(fake, provider="test", model="fake-lc")
    result = model.invoke(
        _messages(), tools=[ToolSpec(name="get_price", description="", parameters={})]
    )
    assert isinstance(result, ChatResult)
    assert result.tool_calls == [ToolCall(id="c1", name="get_price", args={"service": "LIM"})]
    assert result.usage.input_tokens == 10
    assert result.usage.output_tokens == 3
    assert result.model == "fake-lc"
    assert fake.bound_tools
    assert fake.bound_tools[0]["function"]["name"] == "get_price"
    assert [type(m) for m in fake.invocations[0]] == [
        SystemMessage,
        HumanMessage,
        AIMessage,
        ToolMessage,
    ]


def test_from_ai_message_maps_content_and_usage() -> None:
    ai = AIMessage(
        content="Hola",
        usage_metadata={"input_tokens": 7, "output_tokens": 2, "total_tokens": 9},
    )
    result = from_ai_message(ai, model="m", latency_ms=12)
    assert result.content == "Hola"
    assert result.usage.input_tokens == 7
    assert result.usage.output_tokens == 2
    assert result.latency_ms == 12


def test_structured_output_path_returns_parsed_json() -> None:
    fake = LcFakeChatModel(texts=['{"intent": "precios"}'], structured={"intent": "precios"})
    model = LangChainChatModel(fake, provider="test", model="fake-lc")
    schema = {"type": "object", "properties": {"intent": {"type": "string"}}}
    result = model.invoke([ChatMessage(role="user", content="clasifica")], json_schema=schema)
    assert result.parsed == {"intent": "precios"}
    assert result.content == '{"intent": "precios"}'
    assert fake.structured_calls[0]["schema"] == schema
    assert fake.structured_calls[0]["raw"] is True
    assert fake.structured_calls[0]["kwargs"] == {"method": "json_schema"}


def test_timeouts_become_llm_unavailable() -> None:
    fake = LcFakeChatModel(fail_with=TimeoutError("request timed out"))
    model = LangChainChatModel(fake, provider="test", model="fake-lc")
    with pytest.raises(LlmUnavailable):
        model.invoke([ChatMessage(role="user", content="hola")])


def test_provider_errors_become_redacted_llm_errors() -> None:
    canary = "sk-test-canary-123456789012345"
    fake = LcFakeChatModel(fail_with=RuntimeError(f"bad key {canary}"))
    model = LangChainChatModel(fake, provider="test", model="fake-lc")
    with pytest.raises(LlmError) as excinfo:
        model.invoke([ChatMessage(role="user", content="hola")])
    assert canary not in str(excinfo.value)
    assert "sk-***" in str(excinfo.value)


def test_health_defaults_to_model_metadata() -> None:
    model = LangChainChatModel(LcFakeChatModel(), provider="test", model="fake-lc")
    health = model.health()
    assert health.ok is True
    assert health.provider == "test"
    assert health.model == "fake-lc"
