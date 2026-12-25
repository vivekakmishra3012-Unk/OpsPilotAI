"""Embedding provider abstraction (Gemini API + deterministic local hash fallback)."""

import hashlib
import math
import re
from typing import Protocol

import httpx

from app.core.config import get_settings


class EmbeddingError(RuntimeError):
    """Raised when embedding generation fails or returns inconsistent dimensions."""


class EmbeddingProvider(Protocol):
    model_name: str
    dimension: int

    async def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    async def embed_query(self, text: str) -> list[float]: ...


_TOKEN_RE = re.compile(r"[a-z0-9_.-]+")


class LocalHashEmbeddingProvider:
    """Deterministic L2-normalized feature-hashing embeddings for offline dev & tests.

    NOTE: This is NOT a substitute for semantic neural embeddings in production.
    Configure EMBEDDING_PROVIDER=gemini with GEMINI_API_KEY for production retrieval quality.
    """

    def __init__(self, dimension: int = 768) -> None:
        self.model_name = f"local-hash-v1-{dimension}"
        self.dimension = dimension

    def _encode_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dimension
        tokens = _TOKEN_RE.findall(text.lower())
        if not tokens:
            return vec
        # Unigrams + bigrams capture exact codes (e.g. M-102, E-402) and local phrase cues
        features = list(tokens)
        features.extend(f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1))
        for feat in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            raw = int.from_bytes(digest, "little")
            idx = raw % self.dimension
            sign = 1.0 if ((raw >> 32) & 1) == 0 else -1.0
            vec[idx] += sign

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0:
            vec = [v / norm for v in vec]
        return vec

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._encode_one(t) for t in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self._encode_one(text)


class GeminiEmbeddingProvider:
    """Lightweight async Gemini embedding provider using REST API via httpx."""

    def __init__(self, api_key: str, model: str = "gemini-embedding-001", dimension: int = 768):
        if not api_key:
            raise EmbeddingError("GEMINI_API_KEY is required when EMBEDDING_PROVIDER=gemini.")
        self.api_key = api_key
        self.model_name = model
        self.dimension = dimension

    async def _call_embed(self, text: str, task_type: str) -> list[float]:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model_name}:embedContent"
        )
        payload = {
            "model": f"models/{self.model_name}",
            "content": {"parts": [{"text": text}]},
            "taskType": task_type,
            "outputDimensionality": self.dimension,
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            res = await client.post(
                url, json=payload, headers={"x-goog-api-key": self.api_key}
            )
        if res.status_code != 200:
            raise EmbeddingError(f"Gemini embedding request failed (HTTP {res.status_code}).")
        data = res.json()
        values = data.get("embedding", {}).get("values")
        if not isinstance(values, list) or len(values) != self.dimension:
            raise EmbeddingError(
                f"Embedding dimension mismatch: expected {self.dimension}, "
                f"got {len(values) if isinstance(values, list) else 'invalid'}."
            )
        return [float(x) for x in values]

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [await self._call_embed(t, "RETRIEVAL_DOCUMENT") for t in texts]

    async def embed_query(self, text: str) -> list[float]:
        return await self._call_embed(text, "RETRIEVAL_QUERY")


def get_embedding_provider() -> EmbeddingProvider:
    """Return configured embedding provider."""
    settings = get_settings()
    if settings.embedding_provider == "gemini" and settings.gemini_api_key:
        return GeminiEmbeddingProvider(
            api_key=settings.gemini_api_key,
            model=settings.embedding_model,
            dimension=settings.embedding_dim,
        )
    return LocalHashEmbeddingProvider(dimension=settings.embedding_dim)
