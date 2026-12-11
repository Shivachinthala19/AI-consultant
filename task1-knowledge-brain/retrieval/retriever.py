from __future__ import annotations

from typing import Literal

from app.config import settings
from retrieval.vector_store import RetrievedChunk, VectorStore, vector_store


RetrievalMode = Literal["semantic", "keyword", "hybrid"]


class HybridRetriever:
    """Supports semantic, keyword, and hybrid (weighted + RRF) retrieval for evaluation and RAG."""

    def __init__(self, store: VectorStore | None = None) -> None:
        self.store = store or vector_store

    def retrieve(
        self,
        query: str,
        *,
        top_k: int | None = None,
        mode: RetrievalMode | None = None,
    ) -> list[RetrievedChunk]:
        k = top_k or settings.retrieval_top_k
        chosen_mode = (mode or settings.retrieval_mode).lower()

        if chosen_mode == "semantic":
            return self.store.semantic_search(query, top_k=k)
        if chosen_mode == "keyword":
            return self.store.keyword_search(query, top_k=k)

        # Hybrid: fuse semantic and keyword rankings using Reciprocal Rank Fusion + score blend
        sem_results = self.store.semantic_search(query, top_k=max(k * 3, 12))
        kw_results = self.store.keyword_search(query, top_k=max(k * 3, 12))

        merged: dict[str, RetrievedChunk] = {}
        rrf_scores: dict[str, float] = {}

        for rank, item in enumerate(sem_results, start=1):
            merged[item.chunk_id] = item
            rrf_scores[item.chunk_id] = rrf_scores.get(item.chunk_id, 0.0) + (1.0 / (40 + rank))

        for rank, item in enumerate(kw_results, start=1):
            if item.chunk_id in merged:
                merged[item.chunk_id].keyword_score = item.keyword_score
            else:
                merged[item.chunk_id] = item
            rrf_scores[item.chunk_id] = rrf_scores.get(item.chunk_id, 0.0) + (1.0 / (40 + rank))

        max_rrf = max(rrf_scores.values(), default=1.0) or 1.0
        for cid, chunk in merged.items():
            norm_rrf = rrf_scores[cid] / max_rrf
            blended = (0.45 * chunk.semantic_score) + (0.35 * chunk.keyword_score) + (0.20 * norm_rrf)
            chunk.score = round(min(1.0, blended), 4)

        ranked = sorted(merged.values(), key=lambda c: c.score, reverse=True)
        return ranked[:k]


retriever = HybridRetriever()
