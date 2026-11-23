"""Ollama embeddings adapter (D11)."""

from __future__ import annotations

from collections.abc import Sequence

import httpx

from clinic_email_agent.adapters.embeddings._http import batched, post_json
from clinic_email_agent.domain.errors import LlmError


class OllamaEmbeddings:
    """``POST /api/embed`` batch embeddings from the local Ollama server."""

    def __init__(
        self,
        *,
        model: str = "bge-m3",
        base_url: str = "http://127.0.0.1:11434",
        transport: httpx.BaseTransport | None = None,
        retry_delay: float | None = None,
    ) -> None:
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._transport = transport
        self._retry_delay = retry_delay
        self._dim = 0

    @property
    def id(self) -> str:
        return f"ollama:{self._model}:{self._dim}"

    @property
    def dim(self) -> int:
        return self._dim

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for batch in batched(list(texts)):
            payload = post_json(
                f"{self._base_url}/api/embed",
                {"model": self._model, "input": batch},
                transport=self._transport,
                retry_delay=self._retry_delay,
            )
            embeddings = payload.get("embeddings")
            if not isinstance(embeddings, list) or len(embeddings) != len(batch):
                raise LlmError("ollama returned an unexpected embeddings payload")
            for vector in embeddings:
                if not isinstance(vector, list) or not vector:
                    raise LlmError("ollama returned an invalid embedding vector")
                vectors.append([float(value) for value in vector])
        if vectors and not self._dim:
            self._dim = len(vectors[0])
        return vectors


__all__ = ["OllamaEmbeddings"]
