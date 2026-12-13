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
    """Deterministic local fallback embedding when ONNX model weights are unavailable offline."""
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
    """Lightweight ONNX Runtime 384-d embedding service (replaces PyTorch/SentenceTransformers)."""

    def __init__(self, model_name: str | None = None) -> None:
        settings = get_settings()
        self.model_name = model_name or settings.embedding_model
        self._session = None
        self._tokenizer = None
        self._input_names: set[str] = set()
        self._load_failed = False
        self._lock = threading.Lock()

    def _ensure_model(self) -> None:
        if self._session is not None or self._load_failed:
            return
        with self._lock:
            if self._session is not None or self._load_failed:
                return
            if get_settings().app_env == "test":
                self._load_failed = True
                return
            try:
                import onnxruntime as ort
                from huggingface_hub import hf_hub_download
                from tokenizers import Tokenizer

                try:
                    tok_path = hf_hub_download(
                        repo_id=self.model_name, filename="tokenizer.json", local_files_only=True
                    )
                    onnx_path = hf_hub_download(
                        repo_id=self.model_name, filename="onnx/model.onnx", local_files_only=True
                    )
                except Exception:
                    tok_path = hf_hub_download(repo_id=self.model_name, filename="tokenizer.json")
                    onnx_path = hf_hub_download(repo_id=self.model_name, filename="onnx/model.onnx")

                tokenizer = Tokenizer.from_file(tok_path)
                tokenizer.enable_truncation(max_length=256)
                tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")

                sess_opts = ort.SessionOptions()
                sess_opts.intra_op_num_threads = 2
                sess_opts.inter_op_num_threads = 1
                session = ort.InferenceSession(
                    onnx_path,
                    sess_options=sess_opts,
                    providers=["CPUExecutionProvider"],
                )
                self._tokenizer = tokenizer
                self._session = session
                self._input_names = {inp.name for inp in session.get_inputs()}
                logger.info("onnx_embedding_model_loaded", model=self.model_name)
            except Exception as exc:
                logger.warning("embedding_model_fallback", model=self.model_name, error=str(exc))
                self._load_failed = True

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        self._ensure_model()
        if self._session is not None and self._tokenizer is not None:
            encodings = self._tokenizer.encode_batch(texts)
            input_ids = np.array([e.ids for e in encodings], dtype=np.int64)
            attention_mask = np.array([e.attention_mask for e in encodings], dtype=np.int64)
            feeds: dict[str, np.ndarray] = {
                "input_ids": input_ids,
                "attention_mask": attention_mask,
            }
            if "token_type_ids" in self._input_names:
                feeds["token_type_ids"] = np.array([e.type_ids for e in encodings], dtype=np.int64)

            token_embeddings = self._session.run(None, feeds)[0]
            mask_expanded = np.expand_dims(attention_mask, axis=-1).astype(np.float32)
            sum_embeddings = np.sum(token_embeddings * mask_expanded, axis=1)
            sum_mask = np.clip(mask_expanded.sum(axis=1), a_min=1e-9, a_max=None)
            pooled = sum_embeddings / sum_mask
            norms = np.clip(np.linalg.norm(pooled, axis=1, keepdims=True), a_min=1e-12, a_max=None)
            normalized = pooled / norms
            return [np.asarray(v, dtype=float).tolist() for v in normalized]
        return [_deterministic_hash_embedding(t) for t in texts]

    def embed_query(self, query: str) -> list[float]:
        return self.embed_texts([query])[0]


@lru_cache
def get_embedding_service() -> EmbeddingService:
    return EmbeddingService()
