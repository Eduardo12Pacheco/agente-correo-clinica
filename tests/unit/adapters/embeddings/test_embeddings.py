"""Tests for the embedding adapters (D11/T10)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import httpx
import pytest
import respx

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.embeddings.factory import build_embeddings
from clinic_email_agent.adapters.embeddings.fake import FakeEmbeddings
from clinic_email_agent.adapters.embeddings.ollama import OllamaEmbeddings
from clinic_email_agent.adapters.embeddings.openai import OpenAIEmbeddings
from clinic_email_agent.domain.errors import LlmError

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"


def _cos(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_fake_embeddings_are_deterministic_and_normalised() -> None:
    embedder = FakeEmbeddings()
    first = embedder.embed(["limpieza dental"])[0]
    second = embedder.embed(["limpieza dental"])[0]
    assert first == second
    assert len(first) == embedder.dim == 256
    assert embedder.id == "fake:hash:256"
    assert math.isclose(math.sqrt(sum(value * value for value in first)), 1.0, rel_tol=1e-9)


def test_fake_embeddings_shared_tokens_are_closer() -> None:
    embedder = FakeEmbeddings()
    base, partial, unrelated = embedder.embed(["limpieza dental", "limpieza", "endodoncia"])
    assert _cos(base, partial) > _cos(base, unrelated)


def test_fake_embeddings_handle_empty_text() -> None:
    embedder = FakeEmbeddings()
    vector = embedder.embed([""])[0]
    assert len(vector) == 256
    assert all(value == 0.0 for value in vector)


@respx.mock
def test_ollama_embeddings_send_batches_and_discover_dim() -> None:
    payload = json.loads((FIXTURES / "ollama" / "embeddings.json").read_text(encoding="utf-8"))
    route = respx.post("http://127.0.0.1:11500/api/embed").mock(
        return_value=httpx.Response(200, json=payload)
    )
    embedder = OllamaEmbeddings(model="bge-m3", base_url="http://127.0.0.1:11500")
    vectors = embedder.embed(["limpieza", "endodoncia"])
    assert len(vectors) == 2
    assert embedder.dim == len(vectors[0])
    assert embedder.id == f"ollama:bge-m3:{embedder.dim}"
    request = json.loads(route.calls[0].request.content)
    assert request["model"] == "bge-m3"
    assert request["input"] == ["limpieza", "endodoncia"]


@respx.mock
def test_ollama_embeddings_retry_on_server_error(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {"embeddings": [[0.1, 0.2, 0.3]]}
    route = respx.post("http://127.0.0.1:11500/api/embed").mock(
        side_effect=[
            httpx.Response(503, json={"error": "loading model"}),
            httpx.Response(200, json=payload),
        ]
    )
    monkeypatch.setattr("time.sleep", lambda _seconds: None)
    embedder = OllamaEmbeddings(model="bge-m3", base_url="http://127.0.0.1:11500")
    embedder.embed(["limpieza"])
    assert route.call_count == 2


def test_ollama_embeddings_exhausted_retries_raise() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    embedder = OllamaEmbeddings(
        model="bge-m3",
        base_url="http://127.0.0.1:11500",
        transport=httpx.MockTransport(handler),
        retry_delay=0.0,
    )
    with pytest.raises(LlmError):
        embedder.embed(["limpieza"])


@respx.mock
def test_openai_embeddings_send_batch_and_discover_dim() -> None:
    payload = {
        "object": "list",
        "data": [
            {"object": "embedding", "index": 0, "embedding": [0.1, 0.2, 0.3]},
            {"object": "embedding", "index": 1, "embedding": [0.4, 0.5, 0.6]},
        ],
        "model": "text-embedding-3-small",
        "usage": {"prompt_tokens": 4, "total_tokens": 4},
    }
    route = respx.post("https://api.openai.com/v1/embeddings").mock(
        return_value=httpx.Response(200, json=payload)
    )
    embedder = OpenAIEmbeddings(
        model="text-embedding-3-small",
        api_key="sk-test-canary-123456789012345",
    )
    vectors = embedder.embed(["limpieza", "endodoncia"])
    assert vectors == [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]
    assert embedder.dim == 3
    assert embedder.id == "openai:text-embedding-3-small:3"
    request = json.loads(route.calls[0].request.content)
    assert request["input"] == ["limpieza", "endodoncia"]


def test_openai_embeddings_require_a_key() -> None:
    with pytest.raises(LlmError):
        OpenAIEmbeddings(model="text-embedding-3-small", api_key=None)


def test_factory_selects_provider() -> None:
    fake = build_embeddings(AgentSettings(embed_provider="fake"))
    assert isinstance(fake, FakeEmbeddings)
    ollama = build_embeddings(AgentSettings(embed_provider="ollama"))
    assert isinstance(ollama, OllamaEmbeddings)
    with pytest.raises(LlmError):
        build_embeddings(AgentSettings(embed_provider="openai"))
