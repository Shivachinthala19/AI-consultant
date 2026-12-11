from __future__ import annotations

import asyncio
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any, Optional

import httpx

from app.config import settings
from app.db import Database, db
from ingestion.article_extractor import extract_article
from multimodal.image_understander import ImageUnderstander
from retrieval.chunker import chunk_article
from retrieval.vector_store import VectorStore, vector_store


@dataclass
class SitemapEntry:
    url: str
    last_modified: Optional[str] = None


def parse_sitemap_xml(xml_text: str) -> tuple[list[SitemapEntry], list[str]]:
    """
    Parse sitemap XML.
    Returns (article_entries, child_sitemap_urls).
    Deduplicates URLs while preserving order.
    """
    root = ET.fromstring(xml_text)
    entries: list[SitemapEntry] = []
    child_sitemaps: list[str] = []
    seen: set[str] = set()

    def local_name(tag: str) -> str:
        return tag.split("}", 1)[-1].lower()

    root_tag = local_name(root.tag)
    if root_tag == "sitemapindex":
        for sm in root:
            if local_name(sm.tag) != "sitemap":
                continue
            loc = ""
            for child in sm:
                if local_name(child.tag) == "loc" and child.text:
                    loc = child.text.strip()
            if loc and loc not in seen:
                seen.add(loc)
                child_sitemaps.append(loc)
    else:
        for url_node in root:
            if local_name(url_node.tag) != "url":
                continue
            loc = ""
            lastmod = None
            for child in url_node:
                lname = local_name(child.tag)
                if lname == "loc" and child.text:
                    loc = child.text.strip()
                elif lname == "lastmod" and child.text:
                    lastmod = child.text.strip()
            if loc and loc not in seen:
                seen.add(loc)
                entries.append(SitemapEntry(url=loc, last_modified=lastmod))

    return entries, child_sitemaps


async def fetch_with_retry(
    client: httpx.AsyncClient,
    url: str,
    *,
    max_retries: int | None = None,
    timeout: float | None = None,
) -> httpx.Response:
    retries = max_retries if max_retries is not None else settings.crawl_max_retries
    req_timeout = timeout if timeout is not None else settings.crawl_timeout_seconds
    last_exc: Exception | None = None

    for attempt in range(retries + 1):
        try:
            resp = await client.get(url, timeout=req_timeout, follow_redirects=True)
            if resp.status_code in {429, 500, 502, 503, 504} and attempt < retries:
                await asyncio.sleep(0.6 * (2**attempt))
                continue
            resp.raise_for_status()
            return resp
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                await asyncio.sleep(0.6 * (2**attempt))
            else:
                raise
    assert last_exc is not None
    raise last_exc


class SitemapIngestionPipeline:
    """Resumable, polite, fault-isolated sitemap crawler and indexer."""

    def __init__(
        self,
        database: Database | None = None,
        store: VectorStore | None = None,
        image_understander: ImageUnderstander | None = None,
    ) -> None:
        self.db = database or db
        self.store = store or vector_store
        self.image_understander = image_understander or ImageUnderstander()

    async def collect_sitemap_entries(self, client: httpx.AsyncClient, sitemap_url: str) -> list[SitemapEntry]:
        resp = await fetch_with_retry(client, sitemap_url)
        entries, child_sitemaps = parse_sitemap_xml(resp.text)
        seen_urls = {e.url for e in entries}

        for child_url in child_sitemaps:
            await asyncio.sleep(settings.crawl_delay_seconds)
            child_resp = await fetch_with_retry(client, child_url)
            child_entries, _ = parse_sitemap_xml(child_resp.text)
            for ce in child_entries:
                if ce.url not in seen_urls:
                    seen_urls.add(ce.url)
                    entries.append(ce)
        return entries

    async def run(
        self,
        *,
        sitemap_url: str | None = None,
        limit_pages: int | None = 15,
        resume: bool = True,
        force_reprocess: bool = False,
        analyze_images: bool = True,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> dict[str, Any]:
        target_sitemap = sitemap_url or settings.sitemap_url
        job = self.db.create_or_resume_job(target_sitemap, limit_pages, resume)
        job_id = job["id"]

        processed_urls: list[str] = list(job.get("processed_urls", []))
        processed_set = set(processed_urls)
        error_log: list[dict[str, str]] = list(job.get("error_log", []))
        added = int(job.get("added_count", 0))
        updated = int(job.get("updated_count", 0))
        removed = int(job.get("removed_count", 0))
        failed = int(job.get("failed_count", 0))
        unchanged = int(job.get("unchanged_count", 0))

        client_kwargs: dict[str, Any] = {
            "headers": {"User-Agent": "AI-Tech-Consultant-KnowledgeBrain/1.0 (+educational-assignment)"}
        }
        if transport is not None:
            client_kwargs["transport"] = transport

        async with httpx.AsyncClient(**client_kwargs) as client:
            try:
                all_entries = await self.collect_sitemap_entries(client, target_sitemap)
            except Exception as exc:
                error_log.append({"url": target_sitemap, "error": str(exc)})
                self.db.save_job_checkpoint(
                    job_id,
                    added=added,
                    updated=updated,
                    removed=removed,
                    failed=failed + 1,
                    unchanged=unchanged,
                    processed_urls=processed_urls,
                    error_log=error_log,
                    status="failed",
                    finished=True,
                )
                return {
                    "job_id": job_id,
                    "status": "failed",
                    "added": added,
                    "updated": updated,
                    "removed": removed,
                    "failed": failed + 1,
                    "unchanged": unchanged,
                    "processed": len(processed_urls),
                    "errors": error_log,
                }

            target_entries = all_entries[:limit_pages] if limit_pages is not None else all_entries
            semaphore = asyncio.Semaphore(max(1, settings.crawl_max_concurrency))
            lock = asyncio.Lock()

            async def process_entry(entry: SitemapEntry) -> None:
                nonlocal added, updated, failed, unchanged
                if entry.url in processed_set and not force_reprocess:
                    return

                async with semaphore:
                    await asyncio.sleep(settings.crawl_delay_seconds)
                    try:
                        resp = await fetch_with_retry(client, entry.url)
                        extracted = extract_article(resp.text, entry.url, entry.last_modified)
                        article_id, version_id, change_type = self.db.upsert_article_and_version(
                            url=extracted.url,
                            title=extracted.title,
                            last_modified=extracted.last_modified,
                            content_hash=extracted.content_hash,
                            content_markdown=extracted.content_markdown,
                            sections=[
                                {"heading": s.heading, "level": s.level, "paragraphs": s.paragraphs, "steps": s.steps}
                                for s in extracted.sections
                            ],
                            tables=[
                                {"section_heading": t.section_heading, "headers": t.headers, "rows": t.rows}
                                for t in extracted.tables
                            ],
                        )

                        if change_type in {"added", "updated"} or force_reprocess:
                            image_records: list[dict[str, str]] = []
                            if analyze_images:
                                for img in extracted.images[:6]:
                                    analysis = await self.image_understander.analyze_image(
                                        http_client=client,
                                        image_url=img.image_url,
                                        alt_text=img.alt_text,
                                        surrounding_text=img.surrounding_text,
                                        article_title=extracted.title,
                                    )
                                    self.db.upsert_article_image(
                                        article_id=article_id,
                                        image_url=img.image_url,
                                        local_path=analysis.local_path,
                                        alt_text=img.alt_text,
                                        surrounding_text=img.surrounding_text,
                                        visual_description=analysis.visual_description,
                                        uncertainty=analysis.uncertainty,
                                        vision_model=analysis.vision_model,
                                    )
                                    image_records.append(
                                        {
                                            "image_url": img.image_url,
                                            "alt_text": img.alt_text,
                                            "surrounding_text": img.surrounding_text,
                                            "visual_description": analysis.visual_description,
                                            "uncertainty": analysis.uncertainty,
                                        }
                                    )

                            chunks = chunk_article(
                                extracted,
                                article_id=article_id,
                                article_version_id=version_id,
                                image_analyses=image_records,
                            )
                            self.store.replace_article_chunks(article_id, chunks)

                        async with lock:
                            if change_type == "added":
                                added += 1
                            elif change_type == "updated":
                                updated += 1
                            else:
                                unchanged += 1
                            processed_urls.append(entry.url)
                            processed_set.add(entry.url)
                            # Save checkpoint after EVERY page so interrupted runs can resume
                            self.db.save_job_checkpoint(
                                job_id,
                                added=added,
                                updated=updated,
                                removed=removed,
                                failed=failed,
                                unchanged=unchanged,
                                processed_urls=processed_urls,
                                error_log=error_log,
                                status="running",
                                finished=False,
                            )
                    except Exception as exc:
                        async with lock:
                            failed += 1
                            error_log.append({"url": entry.url, "error": str(exc)})
                            self.db.save_job_checkpoint(
                                job_id,
                                added=added,
                                updated=updated,
                                removed=removed,
                                failed=failed,
                                unchanged=unchanged,
                                processed_urls=processed_urls,
                                error_log=error_log,
                                status="running",
                                finished=False,
                            )

            await asyncio.gather(*(process_entry(e) for e in target_entries))

            # Only deactivate removed articles on a full sitemap crawl (when limit_pages is None)
            if limit_pages is None:
                active_urls = {e.url for e in all_entries}
                removed = self.db.deactivate_removed_articles(active_urls)

            final_status = "completed" if failed == 0 else ("partial" if len(processed_urls) > 0 else "failed")
            self.db.save_job_checkpoint(
                job_id,
                added=added,
                updated=updated,
                removed=removed,
                failed=failed,
                unchanged=unchanged,
                processed_urls=processed_urls,
                error_log=error_log,
                status=final_status,
                finished=True,
            )

        return {
            "job_id": job_id,
            "status": final_status,
            "added": added,
            "updated": updated,
            "removed": removed,
            "failed": failed,
            "unchanged": unchanged,
            "processed": len(processed_urls),
            "errors": error_log,
        }


ingestion_pipeline = SitemapIngestionPipeline()
