from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from ingestion.article_extractor import ExtractedArticle


@dataclass
class ArticleChunk:
    id: str
    article_id: str
    article_version_id: str
    chunk_index: int
    section_heading: str
    chunk_type: str  # text | steps | table | image_caption
    content: str
    metadata: dict[str, Any]


def _make_chunk_id(article_id: str, version_id: str, idx: int, kind: str) -> str:
    digest = hashlib.sha256(f"{article_id}:{version_id}:{idx}:{kind}".encode("utf-8")).hexdigest()[:16]
    return f"chk_{digest}"


def chunk_article(
    article: ExtractedArticle,
    *,
    article_id: str,
    article_version_id: str,
    image_analyses: list[dict[str, str]] | None = None,
    max_chars: int = 1200,
) -> list[ArticleChunk]:
    """
    Split an article into retrieval chunks:
    1. Keep section headings, prerequisites/intro paragraphs, and step-by-step lists together.
    2. Preserve table headers with every group of table rows.
    3. Emit dedicated searchable chunks for image descriptions linked to article & section context.
    """
    chunks: list[ArticleChunk] = []
    idx = 0

    base_meta = {
        "article_id": article_id,
        "url": article.url,
        "title": article.title,
        "last_modified": article.last_modified,
        "content_hash": article.content_hash,
    }

    # 1. Section & step chunks
    for sec in article.sections:
        lines: list[str] = [f"Article: {article.title}", f"Section: {sec.heading}"]
        lines.extend(sec.paragraphs)
        if sec.steps:
            lines.append("Steps:")
            lines.extend(sec.steps)
        full_text = "\n".join(lines).strip()
        if len(full_text) <= max_chars:
            chunk_type = "steps" if sec.steps else "text"
            chunks.append(
                ArticleChunk(
                    id=_make_chunk_id(article_id, article_version_id, idx, chunk_type),
                    article_id=article_id,
                    article_version_id=article_version_id,
                    chunk_index=idx,
                    section_heading=sec.heading,
                    chunk_type=chunk_type,
                    content=full_text,
                    metadata={**base_meta, "section_heading": sec.heading, "has_steps": bool(sec.steps)},
                )
            )
            idx += 1
        else:
            # Keep prerequisites (paragraphs) anchored at top of split step chunks when oversized
            prereq = "\n".join(sec.paragraphs)
            items = sec.steps if sec.steps else sec.paragraphs
            buffer: list[str] = [f"Article: {article.title}", f"Section: {sec.heading}"]
            if sec.steps and prereq:
                buffer.append(f"Prerequisites/Context: {prereq[:400]}")
            for item in items:
                candidate = "\n".join(buffer + [item])
                if len(candidate) > max_chars and len(buffer) > 2:
                    chunk_type = "steps" if sec.steps else "text"
                    chunks.append(
                        ArticleChunk(
                            id=_make_chunk_id(article_id, article_version_id, idx, chunk_type),
                            article_id=article_id,
                            article_version_id=article_version_id,
                            chunk_index=idx,
                            section_heading=sec.heading,
                            chunk_type=chunk_type,
                            content="\n".join(buffer),
                            metadata={**base_meta, "section_heading": sec.heading, "has_steps": bool(sec.steps)},
                        )
                    )
                    idx += 1
                    buffer = [f"Article: {article.title}", f"Section: {sec.heading} (continued)"]
                buffer.append(item)
            if len(buffer) > 2:
                chunk_type = "steps" if sec.steps else "text"
                chunks.append(
                    ArticleChunk(
                        id=_make_chunk_id(article_id, article_version_id, idx, chunk_type),
                        article_id=article_id,
                        article_version_id=article_version_id,
                        chunk_index=idx,
                        section_heading=sec.heading,
                        chunk_type=chunk_type,
                        content="\n".join(buffer),
                        metadata={**base_meta, "section_heading": sec.heading, "has_steps": bool(sec.steps)},
                    )
                )
                idx += 1

    # 2. Table chunks (always repeat table headers with every row batch)
    for tbl in article.tables:
        header_line = " | ".join(tbl.headers) if tbl.headers else "Columns: (no header)"
        prefix = f"Article: {article.title}\nSection: {tbl.section_heading}\nTable Headers: {header_line}"
        row_batch: list[str] = []
        for row in tbl.rows:
            row_str = " | ".join(row)
            if len("\n".join([prefix] + row_batch + [row_str])) > max_chars and row_batch:
                chunks.append(
                    ArticleChunk(
                        id=_make_chunk_id(article_id, article_version_id, idx, "table"),
                        article_id=article_id,
                        article_version_id=article_version_id,
                        chunk_index=idx,
                        section_heading=tbl.section_heading,
                        chunk_type="table",
                        content="\n".join([prefix] + row_batch),
                        metadata={**base_meta, "section_heading": tbl.section_heading, "table_headers": tbl.headers},
                    )
                )
                idx += 1
                row_batch = []
            row_batch.append(row_str)
        if row_batch or tbl.headers:
            chunks.append(
                ArticleChunk(
                    id=_make_chunk_id(article_id, article_version_id, idx, "table"),
                    article_id=article_id,
                    article_version_id=article_version_id,
                    chunk_index=idx,
                    section_heading=tbl.section_heading,
                    chunk_type="table",
                    content="\n".join([prefix] + row_batch),
                    metadata={**base_meta, "section_heading": tbl.section_heading, "table_headers": tbl.headers},
                )
            )
            idx += 1

    # 3. Image caption chunks
    for img in image_analyses or []:
        content = (
            f"Article: {article.title}\n"
            f"Screenshot URL: {img.get('image_url', '')}\n"
            f"Alt Text: {img.get('alt_text', '')}\n"
            f"Visual Description: {img.get('visual_description', '')}\n"
            f"Surrounding Context: {img.get('surrounding_text', '')}\n"
            f"Uncertainty: {img.get('uncertainty', '')}"
        ).strip()
        chunks.append(
            ArticleChunk(
                id=_make_chunk_id(article_id, article_version_id, idx, "image_caption"),
                article_id=article_id,
                article_version_id=article_version_id,
                chunk_index=idx,
                section_heading="Screenshot / Visual Guide",
                chunk_type="image_caption",
                content=content,
                metadata={**base_meta, "image_url": img.get("image_url", "")},
            )
        )
        idx += 1

    return chunks
