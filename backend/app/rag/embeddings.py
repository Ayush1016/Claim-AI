from __future__ import annotations

import hashlib
import math
import threading
from functools import lru_cache

import numpy as np

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("claimai.embeddings")

EMBEDDING_DIM = 384


def _deterministic_hash_embedding(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """Deterministic local fallback embedding when SentenceTransformer weights are unavailable offline."""
    vec = [0.0] * dim
    tokens = text.lower().split()
    if not tokens:
        return vec
    for tok in tokens:
        digest = hashlib.sha256(tok.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "big") % dim
        sign = 1.0 if (digest[4] % 2 == 0) else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 6) for v in vec]


class EmbeddingService:
    """Lazy-loaded SentenceTransformers embedding service with deterministic offline fallback."""

    def __init__(self, model_name: str | None = None) -> None:
        settings = get_settings()
        self.model_name = model_name or settings.embedding_model
        self._model = None
        self._load_failed = False
        self._lock = threading.Lock()

    def _ensure_model(self):
        if self._model is not None or self._load_failed:
            return
        with self._lock:
            if self._model is not None or self._load_failed:
                return
            if get_settings().app_env == "test":
                # Fast deterministic embeddings in unit tests to avoid loading PyTorch weights
                self._load_failed = True
                return
            try:
                from sentence_transformers import SentenceTransformer

                try:
                    self._model = SentenceTransformer(self.model_name, local_files_only=True)
                except Exception:
                    self._model = SentenceTransformer(self.model_name)
            except Exception as exc:
                logger.warning("embedding_model_fallback", model=self.model_name, error=str(exc))
                self._load_failed = True

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        self._ensure_model()
        if self._model is not None:
            vecs = self._model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
            return [np.asarray(v, dtype=float).tolist() for v in vecs]
        return [_deterministic_hash_embedding(t) for t in texts]

    def embed_query(self, query: str) -> list[float]:
        return self.embed_texts([query])[0]


@lru_cache
def get_embedding_service() -> EmbeddingService:
    return EmbeddingService()
