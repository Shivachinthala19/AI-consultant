from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from app.config import settings

try:
    import psycopg2
    import psycopg2.extras
    from pgvector.psycopg2 import register_vector

    HAS_PSYCOPG2 = True
except ImportError:  # pragma: no cover - optional when running SQLite-only local dev
    psycopg2 = None  # type: ignore[assignment]
    HAS_PSYCOPG2 = False


SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS articles (
    id TEXT PRIMARY KEY,
    url TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    last_modified TEXT,
    content_hash TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    last_ingested_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS article_versions (
    id TEXT PRIMARY KEY,
    article_id TEXT NOT NULL,
    version_number INTEGER NOT NULL,
    title TEXT NOT NULL,
    content_markdown TEXT NOT NULL,
    sections_json TEXT NOT NULL DEFAULT '[]',
    tables_json TEXT NOT NULL DEFAULT '[]',
    content_hash TEXT NOT NULL,
    ingested_at TEXT NOT NULL,
    UNIQUE(article_id, version_number)
);

CREATE TABLE IF NOT EXISTS article_images (
    id TEXT PRIMARY KEY,
    article_id TEXT NOT NULL,
    image_url TEXT NOT NULL,
    local_path TEXT,
    alt_text TEXT DEFAULT '',
    surrounding_text TEXT DEFAULT '',
    visual_description TEXT DEFAULT '',
    uncertainty TEXT DEFAULT '',
    vision_model TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(article_id, image_url)
);

CREATE TABLE IF NOT EXISTS chunks (
    id TEXT PRIMARY KEY,
    article_id TEXT NOT NULL,
    article_version_id TEXT,
    chunk_index INTEGER NOT NULL,
    section_heading TEXT NOT NULL DEFAULT '',
    chunk_type TEXT NOT NULL DEFAULT 'text',
    content TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    embedding_json TEXT NOT NULL DEFAULT '[]',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_chunks_article_id ON chunks(article_id);

CREATE TABLE IF NOT EXISTS ingestion_jobs (
    id TEXT PRIMARY KEY,
    sitemap_url TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'running',
    limit_pages INTEGER,
    added_count INTEGER NOT NULL DEFAULT 0,
    updated_count INTEGER NOT NULL DEFAULT 0,
    removed_count INTEGER NOT NULL DEFAULT 0,
    failed_count INTEGER NOT NULL DEFAULT 0,
    unchanged_count INTEGER NOT NULL DEFAULT 0,
    processed_urls_json TEXT NOT NULL DEFAULT '[]',
    error_log_json TEXT NOT NULL DEFAULT '[]',
    started_at TEXT NOT NULL,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS escalations (
    id TEXT PRIMARY KEY,
    question TEXT NOT NULL,
    reason TEXT NOT NULL,
    caller_service TEXT NOT NULL DEFAULT 'knowledge-brain',
    context_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL,
    resolved_at TEXT
);

CREATE TABLE IF NOT EXISTS expert_answers (
    id TEXT PRIMARY KEY,
    escalation_id TEXT NOT NULL,
    version_number INTEGER NOT NULL,
    expert_name TEXT NOT NULL,
    approved_answer TEXT NOT NULL,
    scope TEXT NOT NULL DEFAULT 'customer_specific',
    review_notes TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE(escalation_id, version_number)
);

CREATE TABLE IF NOT EXISTS evaluation_results (
    id TEXT PRIMARY KEY,
    task_name TEXT NOT NULL,
    model_name TEXT NOT NULL,
    config_name TEXT NOT NULL,
    metrics_json TEXT NOT NULL,
    cases_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def stable_article_id(url: str) -> str:
    return "art_" + hashlib.sha256(url.strip().encode("utf-8")).hexdigest()[:16]


class Database:
    """Unified database adapter supporting PostgreSQL (+ pgvector) and SQLite."""

    def __init__(self, database_url: Optional[str] = None) -> None:
        self.database_url = database_url or settings.database_url
        self.backend = "postgres" if self.database_url.startswith("postgresql") else "sqlite"
        if self.backend == "sqlite":
            db_path = self.database_url.replace("sqlite:///", "", 1)
            if db_path != ":memory:":
                Path(db_path).parent.mkdir(parents=True, exist_ok=True)
            self._sqlite_path = db_path
        else:
            self._sqlite_path = ""
        self.init_schema()

    @contextmanager
    def connection(self) -> Iterator[Any]:
        if self.backend == "sqlite":
            conn = sqlite3.connect(self._sqlite_path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        else:
            if not HAS_PSYCOPG2:
                raise RuntimeError("psycopg2-binary and pgvector must be installed for PostgreSQL mode.")
            conn = psycopg2.connect(self.database_url)
            register_vector(conn)
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def init_schema(self) -> None:
        if self.backend == "sqlite":
            with self.connection() as conn:
                conn.executescript(SQLITE_SCHEMA)
        else:
            migration_path = Path(__file__).resolve().parent / "migrations" / "001_initial_schema.sql"
            sql = migration_path.read_text(encoding="utf-8")
            with self.connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(sql)

    def _ph(self) -> str:
        return "?" if self.backend == "sqlite" else "%s"

    def _execute(self, conn: Any, sql: str, params: tuple[Any, ...] = ()) -> Any:
        if self.backend == "sqlite":
            return conn.execute(sql, params)
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(sql, params)
        return cur

    # --- Articles & Versions ---

    def get_article_by_url(self, url: str) -> Optional[dict[str, Any]]:
        p = self._ph()
        with self.connection() as conn:
            cur = self._execute(conn, f"SELECT * FROM articles WHERE url = {p}", (url,))
            row = cur.fetchone()
            return dict(row) if row else None

    def upsert_article_and_version(
        self,
        *,
        url: str,
        title: str,
        last_modified: Optional[str],
        content_hash: str,
        content_markdown: str,
        sections: list[dict[str, Any]],
        tables: list[dict[str, Any]],
    ) -> tuple[str, str, str]:
        """Insert or update an article. Returns (article_id, version_id, change_type: added|updated|unchanged)."""
        article_id = stable_article_id(url)
        now = utc_now_iso()
        p = self._ph()
        existing = self.get_article_by_url(url)

        if existing and existing["content_hash"] == content_hash and existing["status"] == "active":
            with self.connection() as conn:
                self._execute(
                    conn,
                    f"UPDATE articles SET last_ingested_at = {p}, last_modified = {p} WHERE id = {p}",
                    (now, last_modified, article_id),
                )
            with self.connection() as conn:
                cur = self._execute(
                    conn,
                    f"SELECT id FROM article_versions WHERE article_id = {p} ORDER BY version_number DESC LIMIT 1",
                    (article_id,),
                )
                vrow = cur.fetchone()
            return article_id, (dict(vrow)["id"] if vrow else ""), "unchanged"

        change_type = "updated" if existing else "added"
        version_id = f"ver_{uuid.uuid4().hex[:16]}"

        with self.connection() as conn:
            if existing:
                self._execute(
                    conn,
                    f"""UPDATE articles
                        SET title = {p}, last_modified = {p}, content_hash = {p},
                            status = 'active', last_ingested_at = {p}, updated_at = {p}
                        WHERE id = {p}""",
                    (title, last_modified, content_hash, now, now, article_id),
                )
                cur = self._execute(
                    conn,
                    f"SELECT COALESCE(MAX(version_number), 0) AS max_v FROM article_versions WHERE article_id = {p}",
                    (article_id,),
                )
                next_ver = int(dict(cur.fetchone())["max_v"]) + 1
            else:
                self._execute(
                    conn,
                    f"""INSERT INTO articles (id, url, title, last_modified, content_hash, status, last_ingested_at, created_at, updated_at)
                        VALUES ({p}, {p}, {p}, {p}, {p}, 'active', {p}, {p}, {p})""",
                    (article_id, url, title, last_modified, content_hash, now, now, now),
                )
                next_ver = 1

            self._execute(
                conn,
                f"""INSERT INTO article_versions
                    (id, article_id, version_number, title, content_markdown, sections_json, tables_json, content_hash, ingested_at)
                    VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p})""",
                (
                    version_id,
                    article_id,
                    next_ver,
                    title,
                    content_markdown,
                    json.dumps(sections),
                    json.dumps(tables),
                    content_hash,
                    now,
                ),
            )
        return article_id, version_id, change_type

    def deactivate_removed_articles(self, active_sitemap_urls: set[str]) -> int:
        """Mark previously active articles absent from a full sitemap as removed and deactivate their chunks."""
        p = self._ph()
        removed = 0
        now = utc_now_iso()
        with self.connection() as conn:
            cur = self._execute(conn, "SELECT id, url FROM articles WHERE status = 'active'")
            rows = [dict(r) for r in cur.fetchall()]
            for row in rows:
                if row["url"] not in active_sitemap_urls:
                    self._execute(
                        conn,
                        f"UPDATE articles SET status = 'removed', updated_at = {p} WHERE id = {p}",
                        (now, row["id"]),
                    )
                    false_val = 0 if self.backend == "sqlite" else False
                    self._execute(
                        conn,
                        f"UPDATE chunks SET is_active = {p} WHERE article_id = {p}",
                        (false_val, row["id"]),
                    )
                    removed += 1
        return removed

    # --- Article Images ---

    def upsert_article_image(
        self,
        *,
        article_id: str,
        image_url: str,
        local_path: Optional[str],
        alt_text: str,
        surrounding_text: str,
        visual_description: str,
        uncertainty: str,
        vision_model: str,
    ) -> str:
        img_id = "img_" + hashlib.sha256(f"{article_id}:{image_url}".encode("utf-8")).hexdigest()[:16]
        now = utc_now_iso()
        p = self._ph()
        with self.connection() as conn:
            self._execute(
                conn,
                f"""INSERT INTO article_images
                    (id, article_id, image_url, local_path, alt_text, surrounding_text, visual_description, uncertainty, vision_model, created_at)
                    VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p})
                    ON CONFLICT (article_id, image_url) DO UPDATE SET
                        local_path = excluded.local_path,
                        alt_text = excluded.alt_text,
                        surrounding_text = excluded.surrounding_text,
                        visual_description = excluded.visual_description,
                        uncertainty = excluded.uncertainty,
                        vision_model = excluded.vision_model""",
                (
                    img_id,
                    article_id,
                    image_url,
                    local_path,
                    alt_text,
                    surrounding_text,
                    visual_description,
                    uncertainty,
                    vision_model,
                    now,
                ),
            )
        return img_id

    def get_images_for_articles(self, article_ids: list[str]) -> list[dict[str, Any]]:
        if not article_ids:
            return []
        p = self._ph()
        placeholders = ", ".join([p] * len(article_ids))
        with self.connection() as conn:
            cur = self._execute(
                conn,
                f"""SELECT ai.*, a.url AS article_url
                    FROM article_images ai
                    JOIN articles a ON a.id = ai.article_id
                    WHERE ai.article_id IN ({placeholders})""",
                tuple(article_ids),
            )
            return [dict(r) for r in cur.fetchall()]

    # --- Ingestion Jobs ---

    def create_or_resume_job(
        self, sitemap_url: str, limit_pages: Optional[int], resume: bool
    ) -> dict[str, Any]:
        p = self._ph()
        if resume:
            with self.connection() as conn:
                cur = self._execute(
                    conn,
                    f"SELECT * FROM ingestion_jobs WHERE status = 'running' AND sitemap_url = {p} ORDER BY started_at DESC LIMIT 1",
                    (sitemap_url,),
                )
                row = cur.fetchone()
                if row:
                    data = dict(row)
                    data["processed_urls"] = self._parse_json(data.get("processed_urls_json"), [])
                    data["error_log"] = self._parse_json(data.get("error_log_json"), [])
                    return data

        job_id = f"job_{uuid.uuid4().hex[:12]}"
        now = utc_now_iso()
        with self.connection() as conn:
            self._execute(
                conn,
                f"""INSERT INTO ingestion_jobs
                    (id, sitemap_url, status, limit_pages, processed_urls_json, error_log_json, started_at)
                    VALUES ({p}, {p}, 'running', {p}, '[]', '[]', {p})""",
                (job_id, sitemap_url, limit_pages, now),
            )
        return {
            "id": job_id,
            "sitemap_url": sitemap_url,
            "status": "running",
            "limit_pages": limit_pages,
            "added_count": 0,
            "updated_count": 0,
            "removed_count": 0,
            "failed_count": 0,
            "unchanged_count": 0,
            "processed_urls": [],
            "error_log": [],
            "started_at": now,
        }

    def save_job_checkpoint(
        self,
        job_id: str,
        *,
        added: int,
        updated: int,
        removed: int,
        failed: int,
        unchanged: int,
        processed_urls: list[str],
        error_log: list[dict[str, str]],
        status: str = "running",
        finished: bool = False,
    ) -> None:
        p = self._ph()
        finished_at = utc_now_iso() if finished else None
        with self.connection() as conn:
            self._execute(
                conn,
                f"""UPDATE ingestion_jobs
                    SET added_count = {p}, updated_count = {p}, removed_count = {p},
                        failed_count = {p}, unchanged_count = {p},
                        processed_urls_json = {p}, error_log_json = {p},
                        status = {p}, finished_at = {p}
                    WHERE id = {p}""",
                (
                    added,
                    updated,
                    removed,
                    failed,
                    unchanged,
                    json.dumps(processed_urls),
                    json.dumps(error_log),
                    status,
                    finished_at,
                    job_id,
                ),
            )

    def get_latest_ingestion_job(self) -> Optional[dict[str, Any]]:
        with self.connection() as conn:
            cur = self._execute(conn, "SELECT * FROM ingestion_jobs ORDER BY started_at DESC LIMIT 1")
            row = cur.fetchone()
            if not row:
                return None
            data = dict(row)
            data["processed_urls"] = self._parse_json(data.get("processed_urls_json"), [])
            data["error_log"] = self._parse_json(data.get("error_log_json"), [])
            return data

    # --- Escalations & Expert Answers ---

    def create_escalation(
        self,
        *,
        question: str,
        reason: str,
        caller_service: str,
        context: dict[str, Any],
    ) -> dict[str, Any]:
        esc_id = f"esc_{uuid.uuid4().hex[:12]}"
        now = utc_now_iso()
        p = self._ph()
        with self.connection() as conn:
            self._execute(
                conn,
                f"""INSERT INTO escalations (id, question, reason, caller_service, context_json, status, created_at)
                    VALUES ({p}, {p}, {p}, {p}, {p}, 'open', {p})""",
                (esc_id, question, reason, caller_service, json.dumps(context), now),
            )
        return {
            "escalation_id": esc_id,
            "question": question,
            "reason": reason,
            "caller_service": caller_service,
            "status": "open",
            "created_at": now,
            "resolved_at": None,
            "versions": [],
        }

    def resolve_escalation(
        self,
        *,
        escalation_id: str,
        expert_name: str,
        approved_answer: str,
        scope: str,
        review_notes: str,
    ) -> dict[str, Any]:
        p = self._ph()
        now = utc_now_iso()
        with self.connection() as conn:
            cur = self._execute(conn, f"SELECT * FROM escalations WHERE id = {p}", (escalation_id,))
            if not cur.fetchone():
                raise KeyError(f"Escalation {escalation_id} not found")

            ver_cur = self._execute(
                conn,
                f"SELECT COALESCE(MAX(version_number), 0) AS max_v FROM expert_answers WHERE escalation_id = {p}",
                (escalation_id,),
            )
            next_version = int(dict(ver_cur.fetchone())["max_v"]) + 1
            ans_id = f"ans_{uuid.uuid4().hex[:12]}"
            self._execute(
                conn,
                f"""INSERT INTO expert_answers
                    (id, escalation_id, version_number, expert_name, approved_answer, scope, review_notes, created_at)
                    VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, {p})""",
                (ans_id, escalation_id, next_version, expert_name, approved_answer, scope, review_notes, now),
            )
            self._execute(
                conn,
                f"UPDATE escalations SET status = 'resolved', resolved_at = {p} WHERE id = {p}",
                (now, escalation_id),
            )
        return {
            "escalation_id": escalation_id,
            "version_number": next_version,
            "status": "resolved",
            "scope": scope,
            "generalizable": scope == "global_doc_gap",
            "expert_name": expert_name,
        }

    def list_escalations(self) -> list[dict[str, Any]]:
        p = self._ph()
        with self.connection() as conn:
            cur = self._execute(conn, "SELECT * FROM escalations ORDER BY created_at DESC")
            results = []
            for row in [dict(r) for r in cur.fetchall()]:
                vcur = self._execute(
                    conn,
                    f"SELECT * FROM expert_answers WHERE escalation_id = {p} ORDER BY version_number DESC",
                    (row["id"],),
                )
                versions = [dict(v) for v in vcur.fetchall()]
                results.append(
                    {
                        "escalation_id": row["id"],
                        "question": row["question"],
                        "reason": row["reason"],
                        "caller_service": row["caller_service"],
                        "status": row["status"],
                        "created_at": str(row["created_at"]),
                        "resolved_at": str(row["resolved_at"]) if row["resolved_at"] else None,
                        "versions": versions,
                    }
                )
            return results

    def delete_escalation(self, escalation_id: str) -> None:
        p = self._ph()
        with self.connection() as conn:
            cur = self._execute(conn, f"SELECT id FROM escalations WHERE id = {p}", (escalation_id,))
            if not cur.fetchone():
                raise KeyError(f"Escalation {escalation_id} not found")
            self._execute(conn, f"DELETE FROM expert_answers WHERE escalation_id = {p}", (escalation_id,))
            self._execute(conn, f"DELETE FROM escalations WHERE id = {p}", (escalation_id,))

    def get_stats(self) -> dict[str, int]:
        active_flag = 1 if self.backend == "sqlite" else True
        p = self._ph()
        with self.connection() as conn:
            articles = int(dict(self._execute(conn, "SELECT COUNT(*) AS c FROM articles").fetchone())["c"])
            active_articles = int(
                dict(self._execute(conn, "SELECT COUNT(*) AS c FROM articles WHERE status = 'active'").fetchone())["c"]
            )
            chunks = int(
                dict(self._execute(conn, f"SELECT COUNT(*) AS c FROM chunks WHERE is_active = {p}", (active_flag,)).fetchone())["c"]
            )
            images = int(dict(self._execute(conn, "SELECT COUNT(*) AS c FROM article_images").fetchone())["c"])
            open_esc = int(
                dict(self._execute(conn, "SELECT COUNT(*) AS c FROM escalations WHERE status = 'open'").fetchone())["c"]
            )
            return {
                "articles": articles,
                "active_articles": active_articles,
                "chunks": chunks,
                "images": images,
                "open_escalations": open_esc,
            }

    @staticmethod
    def _parse_json(raw: Any, default: Any) -> Any:
        if raw is None:
            return default
        if isinstance(raw, (list, dict)):
            return raw
        try:
            return json.loads(raw)
        except Exception:
            return default


db = Database()
