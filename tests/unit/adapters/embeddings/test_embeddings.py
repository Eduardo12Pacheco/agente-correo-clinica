"""Tests for the embedding adapters (D11/T10)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import httpx
import pytest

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


def test_ollama_embeddings_send_batches_and_discover_dim() -> None:
    payload = json.loads((FIXTURES / "ollama" / "embeddings.json").read_text(encoding="utf-8"))
    requests: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        return httpx.Response(200, json=payload)

    embedder = OllamaEmbeddings(
        model="bge-m3",
        base_url="http://127.0.0.1:11500",
        transport=httpx.MockTransport(handler),
    )
    vectors = embedder.embed(["limpieza", "endodoncia"])
    assert len(vectors) == 2
    assert embedder.dim == len(vectors[0])
    assert embedder.id == f"ollama:bge-m3:{embedder.dim}"
    assert requests[0]["model"] == "bge-m3"
    assert requests[0]["input"] == ["limpieza", "endodoncia"]


def test_ollama_embeddings_retry_on_server_error(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {"embeddings": [[0.1, 0.2, 0.3]]}
    attempts: list[int] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        if len(attempts) == 1:
            return httpx.Response(503, json={"error": "loading model"})
        return httpx.Response(200, json=payload)

    monkeypatch.setattr("time.sleep", lambda _seconds: None)
    embedder = OllamaEmbeddings(
        model="bge-m3", base_url="http://127.0.0.1:11500", transport=httpx.MockTransport(handler)
    )
    embedder.embed(["limpieza"])
    assert len(attempts) == 2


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
    requests: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        return httpx.Response(200, json=payload)

    embedder = OpenAIEmbeddings(
        model="text-embedding-3-small",
        api_key="sk-test-canary-123456789012345",
        transport=httpx.MockTransport(handler),
    )
    vectors = embedder.embed(["limpieza", "endodoncia"])
    assert vectors == [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]
    assert embedder.dim == 3
    assert embedder.id == "openai:text-embedding-3-small:3"
    assert requests[0]["input"] == ["limpieza", "endodoncia"]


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
