"""Embedding adapters.

HashingEmbedder (default): deterministic signed feature hashing over word unigrams and bigrams,
L2-normalised. Used by tests and the demo; no network, no keys.

AzureOpenAIEmbedder (optional): calls an Azure OpenAI `text-embedding-3-small` deployment with
`dimensions` set to the stored vector size. Only enabled when FEATURE_AZURE_OPENAI_EMBEDDINGS=true.
"""

from __future__ import annotations

import hashlib
import itertools
import math
import re
from typing import Protocol

import httpx

from app.core.config import Settings
from app.db.models import EMBEDDING_DIM

_TOKEN = re.compile(r"[a-z0-9]+")


class Embedder(Protocol):
    name: str
    dim: int

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


def _features(text: str) -> list[str]:
    words = _TOKEN.findall(text.lower())
    return words + [f"{a}_{b}" for a, b in itertools.pairwise(words)]


class HashingEmbedder:
    name = "hashing-signed-v1"

    def __init__(self, dim: int = EMBEDDING_DIM):
        self.dim = dim

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for feat in _features(text):
            h = hashlib.blake2b(feat.encode(), digest_size=8).digest()
            idx = int.from_bytes(h[:4], "big") % self.dim
            sign = 1.0 if h[4] & 1 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]


class AzureOpenAIEmbedder:
    name = "azure-openai-text-embedding-3-small"

    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        if not settings.azure_openai_endpoint or not settings.azure_openai_api_key:
            raise RuntimeError("AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY are required for azure_openai")
        self.dim = EMBEDDING_DIM
        self._endpoint = settings.azure_openai_endpoint.rstrip("/")
        self._deployment = settings.azure_openai_embedding_deployment
        self._key = settings.azure_openai_api_key
        self._transport = transport

    async def embed(self, texts: list[str]) -> list[list[float]]:
        url = f"{self._endpoint}/openai/deployments/{self._deployment}/embeddings?api-version=2024-02-01"
        async with httpx.AsyncClient(timeout=20.0, transport=self._transport) as client:
            resp = await client.post(
                url,
                headers={"api-key": self._key},
                json={"input": texts, "dimensions": self.dim},
            )
            resp.raise_for_status()
            data = resp.json()["data"]
        return [item["embedding"] for item in sorted(data, key=lambda d: d["index"])]


def get_embedder(settings: Settings) -> Embedder:
    """FEATURE_AZURE_OPENAI_EMBEDDINGS=true selects the Azure adapter; the hashing embedder is the default."""
    if settings.feature_azure_openai_embeddings:
        return AzureOpenAIEmbedder(settings)
    return HashingEmbedder()
