from __future__ import annotations

import hashlib
import math
import re
from typing import Iterable

import httpx
import numpy as np

from app.config import settings


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_]+", text.lower())


def local_deterministic_embed(text: str, dim: int = 384) -> list[float]:
    """
    Zero-dependency deterministic dense embedding using signed feature hashing
    over unigrams, bigrams, and character trigrams (L2-normalized).
    Used for offline development and reproducible tests; swap via EMBEDDING_PROVIDER=voyage|openai.
    """
    vec = np.zeros(dim, dtype=np.float32)
    tokens = _tokenize(text)
    if not tokens:
        return vec.tolist()

    features: list[tuple[str, float]] = []
    for i, tok in enumerate(tokens):
        features.append((f"w:{tok}", 1.0))
        if i + 1 < len(tokens):
            features.append((f"b:{tok}_{tokens[i + 1]}", 1.3))
        if len(tok) >= 4:
            for c in range(len(tok) - 2):
                features.append((f"c:{tok[c:c+3]}", 0.35))

    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        val = int.from_bytes(digest, "little")
        idx = val % dim
        sign = 1.0 if ((val >> 16) & 1) == 0 else -1.0
        vec[idx] += sign * weight

    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec = vec / norm
    return [round(float(x), 6) for x in vec]


class EmbeddingProvider:
    """Unified embedding generator supporting Voyage AI, OpenAI, and local deterministic vectors."""

    def __init__(self) -> None:
        self.provider = settings.embedding_provider.lower()
        self.dim = settings.embedding_dimension

    def embed_texts(self, texts: Iterable[str]) -> list[list[float]]:
        items = list(texts)
        if not items:
            return []

        if self.provider == "voyage" and settings.voyage_api_key.strip():
            return self._embed_voyage(items)
        if self.provider == "openai" and settings.openai_api_key.strip():
            return self._embed_openai(items)
        return [local_deterministic_embed(t, self.dim) for t in items]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_texts([text])[0]

    def _embed_voyage(self, items: list[str]) -> list[list[float]]:
        resp = httpx.post(
            "https://api.voyageai.com/v1/embeddings",
            headers={"Authorization": f"Bearer {settings.voyage_api_key}"},
            json={"input": items, "model": settings.embedding_model},
            timeout=20.0,
        )
        resp.raise_for_status()
        data = resp.json()["data"]
        return [row["embedding"] for row in data]

    def _embed_openai(self, items: list[str]) -> list[list[float]]:
        resp = httpx.post(
            "https://api.openai.com/v1/embeddings",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json={"input": items, "model": settings.embedding_model},
            timeout=20.0,
        )
        resp.raise_for_status()
        data = resp.json()["data"]
        return [row["embedding"] for row in data]


embedding_provider = EmbeddingProvider()
