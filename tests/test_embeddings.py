"""Tests for the OpenAI-compatible embedding provider."""

from __future__ import annotations

import io
import json
import urllib.request
from typing import Any, Self

import pytest

from pmcursor.embeddings import (
    DEFAULT_EMBED_MODEL,
    ENV_EMBED_KEY,
    EmbedUnavailableError,
    OpenAICompatibleEmbedder,
    cosine,
    default_embedder,
)


def test_cosine_basic() -> None:
    assert cosine([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert cosine([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert cosine([1.0, 0.0], [-1.0, 0.0]) == 0.0  # clamped
    assert cosine([], [1.0]) == 0.0
    assert cosine([0.0, 0.0], [1.0, 0.0]) == 0.0


def test_default_embedder_requires_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(ENV_EMBED_KEY, raising=False)
    assert default_embedder() is None
    monkeypatch.setenv(ENV_EMBED_KEY, "sk-test")
    emb = default_embedder()
    assert emb is not None
    assert emb.model == DEFAULT_EMBED_MODEL


class _FakeResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return json.dumps(self._payload).encode()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        return None


def test_embedder_posts_and_reorders(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[dict[str, Any]] = []

    def fake_urlopen(req: urllib.request.Request, timeout: int) -> _FakeResponse:
        body = req.data
        assert isinstance(body, bytes)
        payload = json.loads(body.decode())
        seen.append(payload)
        # Out-of-order indices — provider must restore input order.
        return _FakeResponse(
            {
                "data": [
                    {"index": 1, "embedding": [0.0, 1.0]},
                    {"index": 0, "embedding": [1.0, 0.0]},
                ]
            }
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    emb = OpenAICompatibleEmbedder(api_key="sk-test")
    vectors = emb.embed(["a", "b"])
    assert vectors == [[1.0, 0.0], [0.0, 1.0]]
    assert seen[0]["model"] == DEFAULT_EMBED_MODEL
    assert seen[0]["input"] == ["a", "b"]


def test_embedder_batches_over_64(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = 0

    def fake_urlopen(req: urllib.request.Request, timeout: int) -> _FakeResponse:
        nonlocal calls
        calls += 1
        body = req.data
        assert isinstance(body, bytes)
        payload = json.loads(body.decode())
        return _FakeResponse(
            {
                "data": [
                    {"index": i, "embedding": [float(i)]}
                    for i in range(len(payload["input"]))
                ]
            }
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    emb = OpenAICompatibleEmbedder(api_key="sk-test")
    vectors = emb.embed([f"t{i}" for i in range(70)])
    assert len(vectors) == 70
    assert calls == 2


def test_embedder_unavailable_on_http_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import urllib.error

    def fake_urlopen(req: urllib.request.Request, timeout: int) -> None:
        import http.client as _hc

        raise urllib.error.HTTPError(
            req.full_url, 500, "err", _hc.HTTPMessage(), io.BytesIO(b"")
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    emb = OpenAICompatibleEmbedder(api_key="sk-test")
    with pytest.raises(EmbedUnavailableError):
        emb.embed(["x"])
