from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from typing import Any

import numpy as np

from app.db import Database, db, utc_now_iso
from retrieval.chunker import ArticleChunk
from retrieval.embeddings import embedding_provider


@dataclass
class RetrievedChunk:
    chunk_id: str
    article_id: str
    title: str
    url: str
    section_heading: str
    chunk_type: str
    content: str
    metadata: dict[str, Any]
    semantic_score: float = 0.0
    keyword_score: float = 0.0
    score: float = 0.0


class VectorStore:
    """Stores article chunks + embeddings and executes semantic & keyword search."""

    def __init__(self, database: Database | None = None) -> None:
        self.db = database or db

    def replace_article_chunks(self, article_id: str, chunks: list[ArticleChunk]) -> int:
        """Delete/deactivate old chunks for article_id and insert freshly embedded chunks."""
        p = self.db._ph()
        now = utc_now_iso()
        embeddings = embedding_provider.embed_texts([c.content for c in chunks]) if chunks else []

        with self.db.connection() as conn:
            self.db._execute(conn, f"DELETE FROM chunks WHERE article_id = {p}", (article_id,))
            for chunk, vec in zip(chunks, embeddings):
                if self.db.backend == "sqlite":
                    self.db._execute(
                        conn,
                        f"""INSERT INTO chunks
                            (id, article_id, article_version_id, chunk_index, section_heading, chunk_type,
                             content, metadata_json, embedding_json, is_active, created_at)
                            VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, 1, {p})""",
                        (
                            chunk.id,
                            chunk.article_id,
                            chunk.article_version_id,
                            chunk.chunk_index,
                            chunk.section_heading,
                            chunk.chunk_type,
                            chunk.content,
                            json.dumps(chunk.metadata),
                            json.dumps(vec),
                            now,
                        ),
                    )
                else:
                    self.db._execute(
                        conn,
                        f"""INSERT INTO chunks
                            (id, article_id, article_version_id, chunk_index, section_heading, chunk_type,
                             content, metadata_json, embedding, is_active, created_at)
                            VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, TRUE, {p})""",
                        (
                            chunk.id,
                            chunk.article_id,
                            chunk.article_version_id,
                            chunk.chunk_index,
                            chunk.section_heading,
                            chunk.chunk_type,
                            chunk.content,
                            json.dumps(chunk.metadata),
                            np.array(vec, dtype=np.float32),
                            now,
                        ),
                    )
        return len(chunks)

    def semantic_search(self, query: str, top_k: int = 10) -> list[RetrievedChunk]:
        q_vec = np.array(embedding_provider.embed_query(query), dtype=np.float32)
        q_norm = float(np.linalg.norm(q_vec))
        if q_norm == 0:
            return []

        if self.db.backend == "postgres":
            p = self.db._ph()
            with self.db.connection() as conn:
                cur = self.db._execute(
                    conn,
                    f"""SELECT c.id, c.article_id, c.section_heading, c.chunk_type, c.content, c.metadata_json,
                               a.title, a.url,
                               1 - (c.embedding <=> {p}::vector) AS sim
                        FROM chunks c
                        JOIN articles a ON a.id = c.article_id
                        WHERE c.is_active = TRUE AND a.status = 'active'
                        ORDER BY c.embedding <=> {p}::vector
                        LIMIT {p}""",
                    (q_vec.tolist(), q_vec.tolist(), top_k),
                )
                return [
                    RetrievedChunk(
                        chunk_id=r["id"],
                        article_id=r["article_id"],
                        title=r["title"],
                        url=r["url"],
                        section_heading=r["section_heading"],
                        chunk_type=r["chunk_type"],
                        content=r["content"],
                        metadata=self.db._parse_json(r["metadata_json"], {}),
                        semantic_score=max(0.0, float(r["sim"])),
                        score=max(0.0, float(r["sim"])),
                    )
                    for r in cur.fetchall()
                ]

        # SQLite cosine similarity over stored active chunks
        with self.db.connection() as conn:
            cur = self.db._execute(
                conn,
                """SELECT c.id, c.article_id, c.section_heading, c.chunk_type, c.content, c.metadata_json,
                          c.embedding_json, a.title, a.url
                   FROM chunks c
                   JOIN articles a ON a.id = c.article_id
                   WHERE c.is_active = 1 AND a.status = 'active'""",
            )
            scored: list[RetrievedChunk] = []
            for row in [dict(r) for r in cur.fetchall()]:
                vec = np.array(json.loads(row["embedding_json"]), dtype=np.float32)
                denom = float(np.linalg.norm(vec)) * q_norm
                sim = float(np.dot(vec, q_vec) / denom) if denom > 0 else 0.0
                sim = max(0.0, sim)
                scored.append(
                    RetrievedChunk(
                        chunk_id=row["id"],
                        article_id=row["article_id"],
                        title=row["title"],
                        url=row["url"],
                        section_heading=row["section_heading"],
                        chunk_type=row["chunk_type"],
                        content=row["content"],
                        metadata=self.db._parse_json(row["metadata_json"], {}),
                        semantic_score=sim,
                        score=sim,
                    )
                )
            scored.sort(key=lambda c: c.semantic_score, reverse=True)
            return scored[:top_k]

    def keyword_search(self, query: str, top_k: int = 10) -> list[RetrievedChunk]:
        if self.db.backend == "postgres":
            p = self.db._ph()
            with self.db.connection() as conn:
                cur = self.db._execute(
                    conn,
                    f"""SELECT c.id, c.article_id, c.section_heading, c.chunk_type, c.content, c.metadata_json,
                               a.title, a.url,
                               ts_rank_cd(c.tsv, plainto_tsquery('english', {p})) AS kw_score
                        FROM chunks c
                        JOIN articles a ON a.id = c.article_id
                        WHERE c.is_active = TRUE AND a.status = 'active'
                          AND c.tsv @@ plainto_tsquery('english', {p})
                        ORDER BY kw_score DESC
                        LIMIT {p}""",
                    (query, query, top_k),
                )
                rows = [dict(r) for r in cur.fetchall()]
                max_kw = max((float(r["kw_score"]) for r in rows), default=1.0) or 1.0
                return [
                    RetrievedChunk(
                        chunk_id=r["id"],
                        article_id=r["article_id"],
                        title=r["title"],
                        url=r["url"],
                        section_heading=r["section_heading"],
                        chunk_type=r["chunk_type"],
                        content=r["content"],
                        metadata=self.db._parse_json(r["metadata_json"], {}),
                        keyword_score=float(r["kw_score"]) / max_kw,
                        score=float(r["kw_score"]) / max_kw,
                    )
                    for r in rows
                ]

        # SQLite BM25-inspired keyword matching with title/section boost
        q_tokens = [t for t in re.findall(r"[a-z0-9_]+", query.lower()) if len(t) > 1]
        if not q_tokens:
            return []
        q_set = set(q_tokens)

        with self.db.connection() as conn:
            cur = self.db._execute(
                conn,
                """SELECT c.id, c.article_id, c.section_heading, c.chunk_type, c.content, c.metadata_json,
                          a.title, a.url
                   FROM chunks c
                   JOIN articles a ON a.id = c.article_id
                   WHERE c.is_active = 1 AND a.status = 'active'""",
            )
            docs = [dict(r) for r in cur.fetchall()]

        if not docs:
            return []

        df: dict[str, int] = {t: 0 for t in q_set}
        doc_tokens: list[list[str]] = []
        for d in docs:
            toks = re.findall(r"[a-z0-9_]+", f"{d['title']} {d['section_heading']} {d['content']}".lower())
            doc_tokens.append(toks)
            tok_set = set(toks)
            for t in q_set:
                if t in tok_set:
                    df[t] += 1

        n_docs = len(docs)
        avg_len = sum(len(t) for t in doc_tokens) / max(n_docs, 1)
        results: list[RetrievedChunk] = []
        raw_scores: list[float] = []

        for d, toks in zip(docs, doc_tokens):
            if not toks:
                continue
            tf_counts: dict[str, int] = {}
            for tok in toks:
                if tok in q_set:
                    tf_counts[tok] = tf_counts.get(tok, 0) + 1
            if not tf_counts:
                continue

            bm25 = 0.0
            k1, b = 1.5, 0.75
            for term, tf in tf_counts.items():
                idf = math.log((n_docs - df[term] + 0.5) / (df[term] + 0.5) + 1.0)
                denom = tf + k1 * (1 - b + b * (len(toks) / max(avg_len, 1.0)))
                bm25 += idf * ((tf * (k1 + 1)) / max(denom, 1e-6))

            title_l = f"{d['title']} {d['section_heading']}".lower()
            title_hits = sum(1 for t in q_set if t in title_l)
            bm25 += 0.35 * title_hits
            raw_scores.append(bm25)
            results.append(
                RetrievedChunk(
                    chunk_id=d["id"],
                    article_id=d["article_id"],
                    title=d["title"],
                    url=d["url"],
                    section_heading=d["section_heading"],
                    chunk_type=d["chunk_type"],
                    content=d["content"],
                    metadata=self.db._parse_json(d["metadata_json"], {}),
                    keyword_score=bm25,
                    score=bm25,
                )
            )

        if not results:
            return []
        max_bm25 = max(raw_scores) or 1.0
        # Calibrate keyword score by query term coverage * normalized BM25
        for rc in results:
            content_lower = f"{rc.title} {rc.section_heading} {rc.content}".lower()
            coverage = sum(1 for t in q_set if t in content_lower) / len(q_set)
            norm_score = (0.65 * (rc.keyword_score / max_bm25)) + (0.35 * coverage)
            rc.keyword_score = round(min(1.0, norm_score), 4)
            rc.score = rc.keyword_score

        results.sort(key=lambda c: c.score, reverse=True)
        return results[:top_k]


vector_store = VectorStore()
