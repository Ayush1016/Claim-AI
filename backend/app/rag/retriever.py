from __future__ import annotations

import hashlib
import math
import re
import time
from dataclasses import dataclass
from typing import Literal

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.document import DocumentChunk, DocumentEmbedding
from app.observability.metrics import CACHE_OPERATIONS_TOTAL, RETRIEVAL_DURATION_SECONDS
from app.rag.embeddings import get_embedding_service
from app.security.redaction import detect_prompt_injection, sanitize_untrusted_document_text

logger = get_logger("claimai.retriever")

RetrievalMode = Literal["dense", "hybrid", "hybrid_rerank"]


@dataclass
class RetrievedChunk:
    chunk_id: str
    document_id: str
    policy_version_id: str | None
    page_number: int | None
    section_title: str | None
    content: str
    score: float
    retrieval_mode: str


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _keyword_score(query: str, text: str) -> float:
    q_tokens = set(re.findall(r"[a-z0-9]+", query.lower()))
    if not q_tokens:
        return 0.0
    t_tokens = re.findall(r"[a-z0-9]+", text.lower())
    if not t_tokens:
        return 0.0
    t_set = set(t_tokens)
    overlap = len(q_tokens & t_set)
    tf = sum(t_tokens.count(tok) for tok in q_tokens) / max(1, len(t_tokens))
    return (overlap / len(q_tokens)) * 0.8 + min(0.2, tf)


def reciprocal_rank_fusion(
    ranked_lists: list[list[tuple[str, float]]], k: int = 60
) -> dict[str, float]:
    """Fuse multiple ranked lists using Reciprocal Rank Fusion (RRF)."""
    scores: dict[str, float] = {}
    for lst in ranked_lists:
        for rank, (item_id, _) in enumerate(lst, start=1):
            scores[item_id] = scores.get(item_id, 0.0) + 1.0 / (k + rank)
    return scores


class RetrievalCache:
    """Simple in-memory LRU-like cache (upgradable to Redis) for repeated policy queries."""

    def __init__(self, max_entries: int = 512) -> None:
        self._store: dict[str, list[RetrievedChunk]] = {}
        self.max_entries = max_entries

    def _make_key(
        self, user_id: str, query: str, mode: str, policy_version_id: str | None, top_k: int
    ) -> str:
        raw = f"{user_id}|{mode}|{policy_version_id or ''}|{top_k}|{query.strip().lower()}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get(
        self, user_id: str, query: str, mode: str, policy_version_id: str | None, top_k: int
    ) -> list[RetrievedChunk] | None:
        key = self._make_key(user_id, query, mode, policy_version_id, top_k)
        val = self._store.get(key)
        CACHE_OPERATIONS_TOTAL.labels("retrieval", "hit" if val is not None else "miss").inc()
        return val

    def set(
        self,
        user_id: str,
        query: str,
        mode: str,
        policy_version_id: str | None,
        top_k: int,
        value: list[RetrievedChunk],
    ) -> None:
        if len(self._store) >= self.max_entries:
            self._store.clear()
        key = self._make_key(user_id, query, mode, policy_version_id, top_k)
        self._store[key] = value

    def invalidate_user(self, user_id: str) -> None:
        self._store.clear()


retrieval_cache = RetrievalCache()


def retrieve_chunks(
    db: Session,
    *,
    user_id: str,
    query: str,
    policy_version_id: str | None = None,
    document_id: str | None = None,
    mode: RetrievalMode | None = None,
    top_k: int = 5,
    use_cache: bool = True,
) -> list[RetrievedChunk]:
    """Retrieve relevant chunks strictly scoped to user_id with configurable retrieval mode."""
    settings = get_settings()
    active_mode: RetrievalMode = mode or settings.retrieval_mode  # type: ignore[assignment]
    start = time.perf_counter()

    injected, _ = detect_prompt_injection(query)
    if injected:
        logger.warning("prompt_injection_detected_in_query", user_id=user_id)

    if use_cache and document_id is None:
        cached = retrieval_cache.get(user_id, query, active_mode, policy_version_id, top_k)
        if cached is not None:
            RETRIEVAL_DURATION_SECONDS.labels(active_mode).observe(time.perf_counter() - start)
            return cached

    q = (
        db.query(DocumentChunk, DocumentEmbedding)
        .outerjoin(DocumentEmbedding, DocumentEmbedding.chunk_id == DocumentChunk.id)
        .filter(DocumentChunk.user_id == user_id)
    )
    if policy_version_id:
        q = q.filter(DocumentChunk.policy_version_id == policy_version_id)
    if document_id:
        q = q.filter(DocumentChunk.document_id == document_id)

    rows = q.all()
    if not rows:
        RETRIEVAL_DURATION_SECONDS.labels(active_mode).observe(time.perf_counter() - start)
        return []

    emb_service = get_embedding_service()
    query_vec = emb_service.embed_query(query)

    chunk_map: dict[str, DocumentChunk] = {}
    dense_scores: list[tuple[str, float]] = []
    kw_scores: list[tuple[str, float]] = []

    for chunk, emb in rows:
        chunk_map[chunk.id] = chunk
        vec = list(emb.embedding) if emb and emb.embedding is not None else emb_service.embed_query(chunk.content)
        d_score = _cosine_similarity(query_vec, vec)
        dense_scores.append((chunk.id, d_score))
        kw_scores.append((chunk.id, _keyword_score(query, chunk.content)))

    dense_scores.sort(key=lambda x: x[1], reverse=True)
    kw_scores.sort(key=lambda x: x[1], reverse=True)

    if active_mode == "dense":
        final_ranked = dense_scores[:top_k]
    elif active_mode == "hybrid":
        fused = reciprocal_rank_fusion([dense_scores, kw_scores])
        final_ranked = sorted(fused.items(), key=lambda x: x[1], reverse=True)[:top_k]
    else:
        # hybrid_rerank: fuse top candidates then rerank with cross-encoder or lexical+dense blend
        fused = reciprocal_rank_fusion([dense_scores, kw_scores])
        candidates = sorted(fused.items(), key=lambda x: x[1], reverse=True)[: max(top_k * 3, 15)]
        dense_lookup = dict(dense_scores)
        kw_lookup = dict(kw_scores)
        reranked: list[tuple[str, float]] = []
        for cid, rrf_s in candidates:
            blended = 0.30 * rrf_s * 30.0 + 0.20 * dense_lookup.get(cid, 0.0) + 0.50 * kw_lookup.get(cid, 0.0)
            reranked.append((cid, blended))
        reranked.sort(key=lambda x: x[1], reverse=True)
        final_ranked = reranked[:top_k]

    results: list[RetrievedChunk] = []
    seen_contents: set[str] = set()
    for cid, score in final_ranked:
        ch = chunk_map[cid]
        norm_content = " ".join(ch.content.split()).lower()[:200]
        if norm_content in seen_contents:
            continue
        seen_contents.add(norm_content)
        results.append(
            RetrievedChunk(
                chunk_id=ch.id,
                document_id=ch.document_id,
                policy_version_id=ch.policy_version_id,
                page_number=ch.page_number,
                section_title=ch.section_title,
                content=sanitize_untrusted_document_text(ch.content),
                score=round(float(score), 4),
                retrieval_mode=active_mode,
            )
        )

    if use_cache and document_id is None:
        retrieval_cache.set(user_id, query, active_mode, policy_version_id, top_k, results)

    RETRIEVAL_DURATION_SECONDS.labels(active_mode).observe(time.perf_counter() - start)
    return results
