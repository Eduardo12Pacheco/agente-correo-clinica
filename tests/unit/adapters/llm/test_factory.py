"""Tests for the chat model factory (D10/T10)."""

from __future__ import annotations

import httpx

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.llm.factory import build_chat_model
from clinic_email_agent.adapters.llm.fake import FakeChatModel
from clinic_email_agent.adapters.llm.ollama import OllamaChatModel


def test_fake_provider_returns_the_script_engine() -> None:
    model = build_chat_model(AgentSettings(llm_provider="fake"))
    assert isinstance(model, FakeChatModel)


def test_ollama_provider_returns_the_local_adapter() -> None:
    model = build_chat_model(
        AgentSettings(llm_provider="ollama"),
        transport=httpx.MockTransport(lambda _request: httpx.Response(200, json={})),
    )
    assert isinstance(model, OllamaChatModel)


def test_fake_script_is_passed_through() -> None:
    model = build_chat_model(
        AgentSettings(llm_provider="fake"),
        script={"name": "empty", "strict": False, "turns": [{"respond": {"content": "hola"}}]},
    )
    assert isinstance(model, FakeChatModel)
    assert model.script is not None
    assert model.script.name == "empty"
