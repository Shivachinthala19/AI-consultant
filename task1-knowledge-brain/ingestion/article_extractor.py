from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag


NOISE_SELECTORS = [
    "nav",
    "header",
    "footer",
    "aside",
    "script",
    "style",
    "noscript",
    "iframe",
    ".sidebar",
    ".nav",
    ".navigation",
    ".breadcrumb",
    ".breadcrumbs",
    ".cookie-banner",
    ".advertisement",
    ".ads",
    ".social-share",
    ".related-articles",
    "#header",
    "#footer",
    "#sidebar",
]


@dataclass
class ExtractedImage:
    image_url: str
    alt_text: str
    surrounding_text: str


@dataclass
class ExtractedTable:
    section_heading: str
    headers: list[str]
    rows: list[list[str]]


@dataclass
class ExtractedSection:
    heading: str
    level: int
    paragraphs: list[str] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)


@dataclass
class ExtractedArticle:
    url: str
    title: str
    last_modified: Optional[str]
    content_markdown: str
    sections: list[ExtractedSection]
    tables: list[ExtractedTable]
    images: list[ExtractedImage]
    content_hash: str
    ingested_at: str


def _clean_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _select_main_container(soup: BeautifulSoup) -> Tag:
    for selector in [
        "article",
        "main",
        ".article-body",
        ".article-content",
        ".kb-article",
        "#article-body",
        ".content-body",
        ".support-article",
    ]:
        found = soup.select_one(selector)
        if found and len(_clean_whitespace(found.get_text())) > 80:
            return found
    return soup.body or soup


def extract_article(html: str, url: str, last_modified: Optional[str] = None) -> ExtractedArticle:
    """Parse an HTML help-center page into clean structured sections, tables, and image contexts."""
    soup = BeautifulSoup(html, "html.parser")

    # Title extraction before removing header elements if h1 lives inside header
    h1 = soup.find("h1")
    title_tag = soup.find("title")
    title = _clean_whitespace(h1.get_text()) if h1 else ""
    if not title and title_tag:
        title = _clean_whitespace(title_tag.get_text())
    if not title:
        title = url

    container = _select_main_container(soup)

    # Remove unrelated navigation, ads, and footers from the selected container
    for selector in NOISE_SELECTORS:
        for el in container.select(selector):
            el.decompose()

    sections: list[ExtractedSection] = []
    current_section = ExtractedSection(heading=title, level=1)
    tables: list[ExtractedTable] = []
    images: list[ExtractedImage] = []
    seen_image_urls: set[str] = set()

    for elem in container.find_all(["h1", "h2", "h3", "h4", "p", "ul", "ol", "table", "img"], recursive=True):
        tag_name = elem.name.lower()

        if tag_name in {"h1", "h2", "h3", "h4"}:
            heading_text = _clean_whitespace(elem.get_text())
            if heading_text:
                if current_section.paragraphs or current_section.steps:
                    sections.append(current_section)
                current_section = ExtractedSection(heading=heading_text, level=int(tag_name[1]))

        elif tag_name == "p":
            # Avoid duplicating paragraphs inside tables or list items already processed
            if elem.find_parent(["table", "li"]):
                continue
            txt = _clean_whitespace(elem.get_text())
            if txt:
                current_section.paragraphs.append(txt)

        elif tag_name in {"ul", "ol"}:
            if elem.find_parent(["ul", "ol", "table"]):
                continue
            items = []
            for idx, li in enumerate(elem.find_all("li", recursive=False), start=1):
                li_txt = _clean_whitespace(li.get_text())
                if li_txt:
                    prefix = f"{idx}." if tag_name == "ol" else "-"
                    items.append(f"{prefix} {li_txt}")
            if items:
                current_section.steps.extend(items)

        elif tag_name == "table":
            headers: list[str] = []
            rows: list[list[str]] = []
            thead = elem.find("thead")
            if thead:
                headers = [_clean_whitespace(th.get_text()) for th in thead.find_all(["th", "td"])]
            for tr in elem.find_all("tr"):
                if thead and tr.find_parent("thead"):
                    continue
                cells = [_clean_whitespace(td.get_text()) for td in tr.find_all(["th", "td"])]
                if not cells:
                    continue
                if not headers and tr.find("th"):
                    headers = cells
                else:
                    rows.append(cells)
            if rows or headers:
                tables.append(
                    ExtractedTable(
                        section_heading=current_section.heading,
                        headers=headers,
                        rows=rows,
                    )
                )

        elif tag_name == "img":
            src = (elem.get("src") or elem.get("data-src") or "").strip()
            if not src or src.startswith("data:"):
                continue
            abs_url = urljoin(url, src)
            if abs_url in seen_image_urls:
                continue
            alt_text = _clean_whitespace(elem.get("alt") or elem.get("title") or "")
            if any(skip in abs_url.lower() for skip in ["pixel", "tracker", "favicon", "1x1", "emoji"]):
                continue
            # Gather surrounding text from parent & siblings
            parent_text = _clean_whitespace(elem.parent.get_text()) if elem.parent else ""
            recent_context = " ".join(current_section.paragraphs[-2:] + current_section.steps[-3:])
            surrounding = _clean_whitespace(f"{current_section.heading}. {parent_text} {recent_context}")[:600]
            seen_image_urls.add(abs_url)
            images.append(
                ExtractedImage(
                    image_url=abs_url,
                    alt_text=alt_text,
                    surrounding_text=surrounding,
                )
            )

    if current_section.paragraphs or current_section.steps or not sections:
        sections.append(current_section)

    markdown_parts: list[str] = [f"# {title}", f"Source: {url}"]
    if last_modified:
        markdown_parts.append(f"Last Modified: {last_modified}")
    for sec in sections:
        hashes = "#" * min(max(sec.level, 1), 4)
        markdown_parts.append(f"\n{hashes} {sec.heading}")
        for p in sec.paragraphs:
            markdown_parts.append(p)
        for s in sec.steps:
            markdown_parts.append(s)
    for tbl in tables:
        markdown_parts.append(f"\n### Table ({tbl.section_heading})")
        if tbl.headers:
            markdown_parts.append(" | ".join(tbl.headers))
        for r in tbl.rows:
            markdown_parts.append(" | ".join(r))

    content_markdown = "\n".join(markdown_parts).strip()
    canonical_payload = f"{title}\n{content_markdown}".encode("utf-8")
    content_hash = hashlib.sha256(canonical_payload).hexdigest()

    return ExtractedArticle(
        url=url,
        title=title,
        last_modified=last_modified,
        content_markdown=content_markdown,
        sections=sections,
        tables=tables,
        images=images,
        content_hash=content_hash,
        ingested_at=datetime.now(timezone.utc).isoformat(),
    )
