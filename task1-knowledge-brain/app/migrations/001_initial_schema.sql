-- ==============================================================================
-- AI Tech Consultant — Unified PostgreSQL + pgvector Schema
-- Covers Task 1 (Knowledge Brain), Task 2 (Inbox Agent), Task 3 (Meeting to Scope),
-- and Evaluation Results with stable IDs and audit history.
-- ==============================================================================

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. Articles (current manifest state for each crawled URL)
CREATE TABLE IF NOT EXISTS articles (
    id TEXT PRIMARY KEY,
    url TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    last_modified TEXT,
    content_hash TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active', -- active | removed | failed
    last_ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Article Versions (immutable snapshot each time content_hash changes)
CREATE TABLE IF NOT EXISTS article_versions (
    id TEXT PRIMARY KEY,
    article_id TEXT NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    title TEXT NOT NULL,
    content_markdown TEXT NOT NULL,
    sections_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    tables_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    content_hash TEXT NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(article_id, version_number)
);

-- Article Images (linked to article and surrounding instruction context)
CREATE TABLE IF NOT EXISTS article_images (
    id TEXT PRIMARY KEY,
    article_id TEXT NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    image_url TEXT NOT NULL,
    local_path TEXT,
    alt_text TEXT DEFAULT '',
    surrounding_text TEXT DEFAULT '',
    visual_description TEXT DEFAULT '',
    uncertainty TEXT DEFAULT '',
    vision_model TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(article_id, image_url)
);

-- 3. Chunks and Embeddings (pgvector + tsvector for hybrid retrieval)
CREATE TABLE IF NOT EXISTS chunks (
    id TEXT PRIMARY KEY,
    article_id TEXT NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    article_version_id TEXT REFERENCES article_versions(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    section_heading TEXT NOT NULL DEFAULT '',
    chunk_type TEXT NOT NULL DEFAULT 'text', -- text | table | image_caption | steps
    content TEXT NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    embedding vector(384),
    tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(section_heading, '') || ' ' || content)) STORED,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_chunks_tsv ON chunks USING GIN(tsv);
CREATE INDEX IF NOT EXISTS idx_chunks_article_id ON chunks(article_id);

-- 4. Ingestion Jobs (checkpointed crawl runs + statistics)
CREATE TABLE IF NOT EXISTS ingestion_jobs (
    id TEXT PRIMARY KEY,
    sitemap_url TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'running', -- running | completed | failed | partial
    limit_pages INTEGER,
    added_count INTEGER NOT NULL DEFAULT 0,
    updated_count INTEGER NOT NULL DEFAULT 0,
    removed_count INTEGER NOT NULL DEFAULT 0,
    failed_count INTEGER NOT NULL DEFAULT 0,
    unchanged_count INTEGER NOT NULL DEFAULT 0,
    processed_urls_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    error_log_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ
);

-- 5. Escalations (unanswered or uncertain queries)
CREATE TABLE IF NOT EXISTS escalations (
    id TEXT PRIMARY KEY,
    question TEXT NOT NULL,
    reason TEXT NOT NULL,
    caller_service TEXT NOT NULL DEFAULT 'knowledge-brain',
    context_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'open', -- open | resolved
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMPTZ
);

-- 6. Expert Answers (versioned human resolutions with review history)
CREATE TABLE IF NOT EXISTS expert_answers (
    id TEXT PRIMARY KEY,
    escalation_id TEXT NOT NULL REFERENCES escalations(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    expert_name TEXT NOT NULL,
    approved_answer TEXT NOT NULL,
    scope TEXT NOT NULL DEFAULT 'customer_specific', -- global_doc_gap | customer_specific
    review_notes TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(escalation_id, version_number)
);

-- 7. Emails (Task 2 Inbox Agent)
CREATE TABLE IF NOT EXISTS emails (
    id TEXT PRIMARY KEY,
    external_message_id TEXT UNIQUE,
    sender_email TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    predicted_category TEXT,
    urgency TEXT,
    risk_level TEXT,
    customer_intent TEXT,
    status TEXT NOT NULL DEFAULT 'pending', -- pending | drafted | approved | rejected | escalated | sent_simulated
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. Email Drafts
CREATE TABLE IF NOT EXISTS email_drafts (
    id TEXT PRIMARY KEY,
    email_id TEXT NOT NULL REFERENCES emails(id) ON DELETE CASCADE,
    prompt_version TEXT NOT NULL,
    model_name TEXT NOT NULL,
    draft_reply TEXT NOT NULL,
    sources_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    needs_human_approval BOOLEAN NOT NULL DEFAULT TRUE,
    suggested_next_action TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 9. Human Feedback
CREATE TABLE IF NOT EXISTS human_feedback (
    id TEXT PRIMARY KEY,
    email_id TEXT NOT NULL REFERENCES emails(id) ON DELETE CASCADE,
    draft_id TEXT NOT NULL REFERENCES email_drafts(id) ON DELETE CASCADE,
    predicted_category TEXT NOT NULL,
    retrieved_sources_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    generated_draft TEXT NOT NULL,
    human_edited_reply TEXT,
    final_sent_reply TEXT,
    model_name TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    approval_outcome TEXT NOT NULL, -- approved_no_edit | edited_and_approved | rejected | escalated
    feedback_reason TEXT DEFAULT '',
    reviewer TEXT NOT NULL DEFAULT 'human-reviewer',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 10. Prompt Versions
CREATE TABLE IF NOT EXISTS prompt_versions (
    version TEXT PRIMARY KEY,
    task_name TEXT NOT NULL,
    system_prompt TEXT NOT NULL,
    notes TEXT DEFAULT '',
    regression_passed BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 11. Autonomy Counters (20-consecutive-approval rule)
CREATE TABLE IF NOT EXISTS autonomy_counters (
    category TEXT PRIMARY KEY,
    consecutive_no_edit INTEGER NOT NULL DEFAULT 0,
    total_approved INTEGER NOT NULL DEFAULT 0,
    total_edited_or_rejected INTEGER NOT NULL DEFAULT 0,
    eligible_for_trial BOOLEAN NOT NULL DEFAULT FALSE,
    autonomy_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    manual_kill_switch BOOLEAN NOT NULL DEFAULT FALSE,
    high_risk_always_human BOOLEAN NOT NULL DEFAULT TRUE,
    last_reset_reason TEXT DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 12. Projects (Task 3 Meeting to Scope)
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    client_name TEXT NOT NULL,
    approved_baseline_scope_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 13. Meetings and Transcripts
CREATE TABLE IF NOT EXISTS meetings (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    is_followup BOOLEAN NOT NULL DEFAULT FALSE,
    raw_transcript TEXT NOT NULL,
    sections_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    contradictions_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    missing_details_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 14. Requirements
CREATE TABLE IF NOT EXISTS requirements (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    meeting_id TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    req_code TEXT NOT NULL,
    description TEXT NOT NULL,
    transcript_source TEXT NOT NULL,
    status TEXT NOT NULL, -- confirmed | unclear | disputed
    priority TEXT NOT NULL,
    origin TEXT NOT NULL DEFAULT 'client_explicit', -- client_explicit | ai_assumption
    feasibility_classification TEXT, -- existing_configuration | existing_feature_with_limitations | potential_custom_development | needs_clarification
    existing_product_solution TEXT DEFAULT '',
    acceptance_criteria_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    dependencies_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    estimate_status TEXT NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 15. Scope Versions
CREATE TABLE IF NOT EXISTS scope_versions (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    meeting_id TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    is_baseline BOOLEAN NOT NULL DEFAULT FALSE,
    is_human_approved BOOLEAN NOT NULL DEFAULT FALSE,
    scope_json JSONB NOT NULL,
    diff_from_baseline_json JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 16. Developer Tasks and Estimates
CREATE TABLE IF NOT EXISTS developer_tasks (
    id TEXT PRIMARY KEY,
    scope_version_id TEXT NOT NULL REFERENCES scope_versions(id) ON DELETE CASCADE,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    low_hours NUMERIC(8,2) NOT NULL,
    likely_hours NUMERIC(8,2) NOT NULL,
    high_hours NUMERIC(8,2) NOT NULL,
    reasoning TEXT NOT NULL,
    assumptions_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    dependencies_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    uncertainty TEXT NOT NULL
);

-- 17. Proposals and Approvals
CREATE TABLE IF NOT EXISTS proposals (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    scope_version_id TEXT NOT NULL REFERENCES scope_versions(id) ON DELETE CASCADE,
    proposal_markdown TEXT NOT NULL,
    proposal_json JSONB NOT NULL,
    approval_status TEXT NOT NULL DEFAULT 'pending_human_approval', -- pending_human_approval | approved | rejected
    approved_by TEXT,
    approval_notes TEXT DEFAULT '',
    approved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 18. Evaluation Results
CREATE TABLE IF NOT EXISTS evaluation_results (
    id TEXT PRIMARY KEY,
    task_name TEXT NOT NULL,
    model_name TEXT NOT NULL,
    config_name TEXT NOT NULL,
    metrics_json JSONB NOT NULL,
    cases_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
