# Database Design Explained

The project defines **18 core tables** in `task1-knowledge-brain/app/migrations/001_initial_schema.sql` using PostgreSQL 16 + `pgvector`:

1. **Knowledge Brain (Task 1)**:
   - `articles` & `article_versions`: Keeps a stable ID per URL and saves an immutable version whenever a page's `content_hash` changes. Removed pages are marked `removed` (never silently erased without audit history).
   - `article_images`: Stores downloaded screenshot references, surrounding article text, Claude Vision descriptions, and explicit uncertainty notes.
   - `chunks`: Stores heading-aware text, table, and image-caption chunks with both a 384-dim `vector(384)` embedding and a PostgreSQL `tsvector` column for hybrid (semantic + keyword) search.
   - `ingestion_jobs`: Saves processed URLs after every page so interrupted crawls can resume cleanly.
   - `escalations` & `expert_answers`: Tracks unanswered questions and versioned expert resolutions, separating `customer_specific` answers from `global_doc_gap` updates.

2. **Inbox Agent (Task 2)**:
   - `emails`, `email_drafts`, `human_feedback`: Tracks incoming emails, duplicate message IDs, generated drafts, and human edits/rejections.
   - `prompt_versions`: Versioned prompts with regression test pass flags and rollback support.
   - `autonomy_counters`: Tracks the 20-consecutive-no-edit counter per category with a manual kill switch and high-risk guardrails.

3. **Meeting to Scope (Task 3)**:
   - `projects`, `meetings`, `requirements`, `scope_versions`, `developer_tasks`, `proposals`: Tracks transcripts, structured requirements with transcript timestamps, human-approved baseline pointers, 3-point estimates (low/likely/high), and proposal approvals.

4. **Evaluations**:
   - `evaluation_results`: Stores real benchmark outputs across models and configurations.
