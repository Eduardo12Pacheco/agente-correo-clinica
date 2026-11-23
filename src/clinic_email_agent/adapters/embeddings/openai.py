"""OpenAI embeddings adapter (D11)."""

from __future__ import annotations

from collections.abc import Sequence

import httpx

from clinic_email_agent.adapters.embeddings._http import batched, post_json
from clinic_email_agent.domain.errors import LlmError

_DEFAULT_URL = "https://api.openai.com/v1/embeddings"


class OpenAIEmbeddings:
    """``POST /v1/embeddings`` over httpx so no extra dependency is needed."""

    def __init__(
        self,
        *,
        model: str = "text-embedding-3-small",
        api_key: str | None,
        base_url: str = _DEFAULT_URL,
        transport: httpx.BaseTransport | None = None,
        retry_delay: float | None = None,
    ) -> None:
        if not api_key:
            raise LlmError("OPENAI_API_KEY is not configured")
        self._model = model
        self._api_key = api_key
        self._url = base_url if base_url.startswith("http") else f"https://api.openai.com{base_url}"
        self._transport = transport
        self._retry_delay = retry_delay
        self._dim = 0

    @property
    def id(self) -> str:
        return f"openai:{self._model}:{self._dim}"

    @property
    def dim(self) -> int:
        return self._dim

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for batch in batched(list(texts)):
            body = post_json(
                self._url,
                {"model": self._model, "input": batch},
                transport=self._transport,
                retry_delay=self._retry_delay,
            )
            data = body.get("data")
            if not isinstance(data, list) or len(data) != len(batch):
                raise LlmError("openai returned an unexpected embeddings payload")
            for item in data:
                vector = item.get("embedding") if isinstance(item, dict) else None
                if not isinstance(vector, list) or not vector:
                    raise LlmError("openai returned an invalid embedding vector")
                vectors.append([float(value) for value in vector])
        if vectors and not self._dim:
            self._dim = len(vectors[0])
        return vectors


__all__ = ["OpenAIEmbeddings"]
