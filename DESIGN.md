# System Design Document — AI Tech Consultant

## 1. Business Problem

Software consulting and support teams working on platforms like **Brilliant Directories** face three recurring operational bottlenecks:

1. **Fragmented Product Knowledge**: Support agents and solutions architects waste time manually searching dozens of help-center articles and screenshots, risking inconsistent answers or hallucinated features.
2. **High-Volume, Mixed-Risk Support Inbox**: Customer emails mix low-risk how-to questions with high-risk refund demands, complaints, and custom pricing requests. Unchecked automation creates legal and financial exposure.
3. **Slow, Error-Prone Pre-Sales Scoping**: Turning discovery call transcripts into accurate Statements of Work (SOWs) and developer estimates often misses native platform features (leading to unnecessary custom-code quotes) or loses track of scope creep across follow-up calls.

The **AI Tech Consultant** solves all three problems with one connected architecture where every downstream workflow verifies product capabilities through a single grounded Knowledge Brain HTTP API.

---

## 2. High-Level Architecture & Service Boundaries

```
+-------------------------------------------------------------------+
|                   React + Vite Dashboard (5173)                   |
|   [1. Knowledge Chat]   [2. Inbox Agent]   [3. Meeting to Scope]  |
+------------+--------------------+--------------------+------------+
             | HTTP               | HTTP               | HTTP
             v                    v                    v
+--------------------+  +-------------------+  +--------------------+
| Task 1: Knowledge  |  | Task 2: Inbox     |  | Task 3: Meeting to |
| Brain (FastAPI)    |  | Agent (Node/TS)   |  | Scope (FastAPI)    |
| Port 8001          |  | Port 8002         |  | Port 8003          |
+---------+----------+  +---------+---------+  +---------+----------+
          |                       |                      |
          |       HTTP POST /query & /escalations        |
          +<----------------------+----------------------+
          |
          v
+-------------------------------------------------------------------+
|      PostgreSQL 16 + pgvector (or SQLite local dev adapter)       |
|  18 unified tables: articles, chunks, escalations, emails, SOWs   |
+-------------------------------------------------------------------+
```

### Critical Architectural Invariant: Single Source of Truth
- **Task 2** (`src/knowledge-client/client.ts`) and **Task 3** (`app/knowledge_client.py`) communicate with **Task 1** exclusively over HTTP (`POST /query`, `POST /escalations`, `GET /health`).
- Neither Task 2 nor Task 3 ever imports Task 1's crawler, chunker, embedder, or vector queries.
- Both clients enforce strict timeouts (`8000ms` / `8.0s`), bounded retries, schema validation (Zod / Pydantic), and **fail-closed degradation**: if Task 1 is unreachable, Task 2 refuses to fabricate technical steps and Task 3 marks requirements `needs_clarification` rather than guessing.

---

## 3. Detailed Module Design Choices

### Task 1 — Knowledge Brain (`task1-knowledge-brain`)
- **Resumable Sitemap Ingestion (`ingestion/sitemap_crawler.py`)**:
  - Parses both `<urlset>` and `<sitemapindex>` XML with URL deduplication.
  - Uses `asyncio.Semaphore` concurrency limits, polite inter-request delays, exponential backoff retries (`429/5xx`/timeouts), and isolated per-article error handling so a single 404/500 never aborts the crawl.
  - Saves `processed_urls` checkpoints after **every** page so interrupted runs resume cleanly (`resume=True`).
  - **Safe Deactivation Rule**: Removed-article deactivation (`status = 'removed'` + `chunks.is_active = false`) runs **only** when `limit_pages is None` (a full sitemap sweep), preventing partial 10–20 page test crawls from mistakenly deactivating the rest of the help center.
- **Structure-Preserving Extraction & Chunking (`ingestion/article_extractor.py`, `retrieval/chunker.py`)**:
  - Strips navigation, headers, footers, sidebars, scripts, and ad containers before parsing.
  - Keeps prerequisites and numbered steps together in `steps` chunks and repeats table column headers on every `table` chunk so rows never lose column meaning.
- **Multimodal Image Understanding (`multimodal/image_understander.py`)**:
  - Downloads valid images (capped at 4 MB, MIME-checked), links each image to surrounding article text, and prompts Claude Vision to describe ONLY clearly visible UI elements while recording explicit `uncertainty` whenever anything is blurred or unreadable.
  - Indexes visual descriptions as searchable `image_caption` chunks and returns them alongside answers.
- **Hybrid Retrieval & Grounding Gate (`retrieval/retriever.py`, `retrieval/rag.py`)**:
  - Blends vector cosine similarity (`pgvector` `<=>` or SQLite numpy fallback), keyword BM25/`tsvector`, and Reciprocal Rank Fusion (RRF).
  - Applies an evidence gate (`top_score >= MIN_EVIDENCE_SCORE` and domain-stopword-filtered `term_overlap >= 0.45`) BEFORE calling Claude, automatically creating an open escalation when evidence is insufficient.
  - Wraps all retrieved chunks in `<untrusted_evidence>` XML tags to mitigate indirect prompt injection embedded inside web pages.
- **Human Escalations & Daily Sync (`app/db.py`, `ingestion/scheduler.py`)**:
  - Expert resolutions are versioned in `expert_answers` (`version_number`, `expert_name`, `review_notes`) and tagged `customer_specific` vs `global_doc_gap` so one-off customer exceptions never leak into general guidance.
  - APScheduler (`CronTrigger`) runs daily sitemap delta checks at `02:00 UTC`.

### Task 2 — Inbox Agent (`task2-inbox-agent`)
- **Language & Validation Choice**: Built in TypeScript + Express + Zod to verify cross-language HTTP interoperability with Python Task 1.
- **Safety Guardrails (`src/drafting/drafter.ts`)**:
  - Mandatory human approval (`needs_human_approval = true`) is enforced in deterministic code—not just prompt instructions—for `Refund or cancellation`, `Complaint`, `Quote request`, `Project request`, any `high` risk email, or whenever Task 1 is unavailable/insufficient.
  - Duplicate email processing is prevented via `external_message_id`, and duplicate sends are blocked with HTTP `409 Conflict` once `status === 'simulated_sent'`.
- **20-Consecutive-Approval Autonomy Rule (`src/feedback/autonomy.ts`)**:
  - Normalizes whitespace and compares `generated_draft` against `final_sent_reply`. Only exact unedited approvals increment the category streak. Any edit, rejection, or escalation resets the streak to `0` and immediately disables trial autonomy.
  - High-risk categories (`Refund or cancellation`, `Complaint`, `Quote request`, `Project request`) carry `high_risk_always_human = true`, making trial autonomy structurally impossible for those categories.
  - Includes a per-category manual kill switch and full audit log.
- **Prompt Versioning (`src/feedback/prompt-registry.ts`)**:
  - New prompt versions must pass automated regression checks (ensuring grounding and no-refund-promise guardrails remain intact) before activation, with one-click rollback.

### Task 3 — Meeting to Scope of Work (`task3-meeting-to-scope`)
- **Staged Transcript Processing (`transcripts/loader.py`, `agents/transcript_analyst.py`)**:
  - Long transcripts are split into timestamp/speaker-preserving sections, extracted per section, and merged to surface cross-section contradictions (e.g., timeline shifts) and missing details.
  - Explicitly labels every requirement as `client_explicit` vs `ai_assumption`.
- **5-Agent Workflow (`agents/orchestrator.py`)**:
  - `TranscriptAnalystAgent` -> `ProductFeasibilityAgent` (HTTP calls to Task 1) -> `ScopeAgent` -> `EstimationAgent` (3-point low/likely/high across 8 developer task categories + configurable hourly rate) -> `ProposalAgent` (`pending_human_approval`).
  - Missing KB search results never assume a feature does not exist; `ProductFeasibilityAgent` creates a Task 1 escalation and flags `needs_clarification`.
- **Baseline-Locked Follow-Up Diff (`scope_diff/comparator.py`)**:
  - `POST /projects/{id}/followup` refuses to run (`HTTP 409`) unless a **human-approved baseline** exists, preventing drift comparisons against unapproved AI drafts.

---

## 4. Model & Database Choices

| Component | Primary Choice | Rationale |
| :--- | :--- | :--- |
| **Primary Reasoning / Vision / Drafting** | Claude (`claude-sonnet-5-5` via Anthropic SDK) | Strong instruction following, native vision for screenshots, and XML-tag prompt-injection separation. |
| **Fast Classification / Section Extraction** | Claude Haiku (`claude-haiku-5-5`) | Lower latency and cost for high-volume email classification and transcript section map steps. |
| **Database & Vector Store** | PostgreSQL 16 + `pgvector` (`001_initial_schema.sql`) | Single ACID store combining relational audit tables, `vector(384)` HNSW/cosine search, and `tsvector` GIN full-text search. |
| **Local Zero-Setup Fallback** | SQLite + NumPy cosine/BM25 & JSON state | Lets beginners run and test every endpoint locally when Docker/Postgres is not yet installed. |

---

## 5. Known Limitations & Future Improvements

1. **Local Environment Verification**: In this workspace, Docker, PostgreSQL, and `ANTHROPIC_API_KEY` were not pre-installed, so automated verification ran against the SQLite/NumPy vector adapter and deterministic test doubles (`LLM_PROVIDER=mock`), while live Anthropic SDK and `pgvector` paths are implemented and ready once credentials/Docker are supplied.
2. **Local Hash Embeddings vs Neural Embeddings**: As measured in `EVALS.md`, our offline 384-dim feature-hashing embedder scores lower on pure semantic search (`0.5909`) than keyword/hybrid (`0.9545`). Switching `.env` to `EMBEDDING_PROVIDER=voyage` (`voyage-3-lite`) unlocks true neural semantic matching for synonyms.
3. **Simulated Email & Unimplemented Auth**: Task 2 clearly labels all sends as `SIMULATED`; production deployment should add SMTP/SendGrid webhooks, OAuth2/RBAC for human reviewers, and persistent PostgreSQL pooling across Tasks 2 and 3.
