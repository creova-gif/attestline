"""Embedding-based evidence retrieval for the semantic drift audit.

Optional, dependency-free: the provider calls any OpenAI-compatible
``POST {base}/embeddings`` endpoint via urllib (OpenAI, Azure, Ollama,
vLLM). Enabled by ``PMCURSOR_EMBED_KEY``; when unset the audit falls
back to the IDF keyword scorer unchanged.
"""

from __future__ import annotations

import http.client
import json
import math
import os
import urllib.error
import urllib.request
from typing import Protocol, runtime_checkable

from pmcursor.publisher import _validate_outbound_url

ENV_EMBED_BASE = "PMCURSOR_EMBED_BASE"
ENV_EMBED_KEY = "PMCURSOR_EMBED_KEY"
ENV_EMBED_MODEL = "PMCURSOR_EMBED_MODEL"
DEFAULT_EMBED_BASE = "https://api.openai.com/v1"
DEFAULT_EMBED_MODEL = "text-embedding-3-small"

_EMBED_BATCH = 64
_HTTP_TIMEOUT_SECONDS = 30


class EmbedUnavailableError(RuntimeError):
    """Raised when a requested embedding backend is not usable."""


@runtime_checkable
class Embedder(Protocol):
    """Minimal batch-embedding interface consumed by evidence retrieval."""

    @property
    def model(self) -> str:
        """Embedding model identifier, for report metadata."""
        ...

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one vector per input text."""
        ...


class OpenAICompatibleEmbedder:
    """Embedder for any OpenAI-compatible ``/embeddings`` endpoint."""

    def __init__(
        self,
        *,
        base_url: str = DEFAULT_EMBED_BASE,
        api_key: str | None = None,
        model: str = DEFAULT_EMBED_MODEL,
    ) -> None:
        resolved_key = api_key if api_key is not None else os.environ.get(ENV_EMBED_KEY, "")
        if not resolved_key.strip():
            raise EmbedUnavailableError(
                f"{ENV_EMBED_KEY} is not set. Set it or omit --embed for "
                "keyword-scored retrieval."
            )
        self._base = base_url.rstrip("/")
        self._key = resolved_key
        self._model = model

    @property
    def model(self) -> str:
        return self._model

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for i in range(0, len(texts), _EMBED_BATCH):
            vectors.extend(self._embed_batch(texts[i : i + _EMBED_BATCH]))
        return vectors

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        url = f"{self._base}/embeddings"
        _validate_outbound_url(url, allow_private_urls=True)
        payload = {"model": self._model, "input": texts}
        req = urllib.request.Request(  # noqa: S310 — URL validated above
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=_HTTP_TIMEOUT_SECONDS) as resp:  # noqa: S310
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            raise EmbedUnavailableError(
                f"Embedding endpoint returned HTTP {exc.code} for {url!r}"
            ) from exc
        except (OSError, http.client.HTTPException) as exc:
            # URLError ⊂ OSError covers connect failures; HTTPException
            # covers truncated/InvalidURL reads.
            raise EmbedUnavailableError(
                f"Embedding endpoint unreachable for {url!r}: {exc}"
            ) from exc
        try:
            data = json.loads(raw)
            rows = sorted(data["data"], key=lambda row: row["index"])
            return [list(row["embedding"]) for row in rows]
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise EmbedUnavailableError(
                f"Embedding endpoint returned malformed data for {url!r}"
            ) from exc


def cosine(a: list[float], b: list[float]) -> float:
    """Cosine similarity, clamped to [0, 1] for scoring."""
    if not a or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(0.0, dot / (norm_a * norm_b))


def default_embedder() -> Embedder | None:
    """Return an OpenAI-compatible embedder when configured, else None."""
    if not os.environ.get(ENV_EMBED_KEY, "").strip():
        return None
    try:
        return OpenAICompatibleEmbedder(
            base_url=os.environ.get(ENV_EMBED_BASE, DEFAULT_EMBED_BASE),
            model=os.environ.get(ENV_EMBED_MODEL, DEFAULT_EMBED_MODEL),
        )
    except EmbedUnavailableError:
        return None
