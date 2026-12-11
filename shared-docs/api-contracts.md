# API Contracts

## Task 1 — Knowledge Brain (`http://localhost:8001`)
- `GET /health` -> `{ status, db_backend, llm_provider, article_count, chunk_count, open_escalations }`
- `POST /query` -> Request: `{ question, top_k?, retrieval_mode?, caller_context? }`
  Response: `{ query_id, answer, status ("answered" | "insufficient_evidence"), sources: [{ article_id, title, url, section, score, snippet }], confidence (nullable float, calibrated), needs_human, escalation_id?, image_references: [{ image_url, article_url, caption, visual_description, uncertainty }] }`
- `POST /ingestion/run` -> Request: `{ limit_pages?: 20, resume?: true, force_reprocess?: false, sitemap_url?: string }`
  Response: `{ job_id, status, added, updated, removed, failed, unchanged, processed }`
- `GET /ingestion/status` -> `{ latest_job, totals: { articles, active_articles, chunks, images }, scheduler_next_run }`
- `POST /escalations` -> `{ question, reason, caller_service?, context? }` -> `{ escalation_id, status, created_at }`
- `POST /escalations/{id}/resolve` -> `{ expert_name, approved_answer, scope ("global_doc_gap" | "customer_specific"), notes? }` -> `{ escalation_id, version, status, generalizable }`
- `GET /escalations` -> list of open/resolved escalations with version history

## Task 2 — Inbox Agent (`http://localhost:8002`)
- `GET /health` -> service status + Task 1 reachability + autonomy summary
- `GET /emails` -> list of emails (dataset + submitted) with latest draft & status
- `POST /emails/process` -> classify email, call Task 1 `POST /query`, generate structured draft
- `POST /emails/{id}/review` -> `{ action: "approve" | "edit" | "reject" | "escalate", final_reply?, reason?, reviewer? }`
- `GET /feedback` -> audit log of feedback, repeated-correction clusters, prompt versions
- `POST /prompts/activate` -> run regression suite and activate prompt version (or rollback)
- `GET /autonomy` & `POST /autonomy/toggle` -> per-category 20-consecutive-approval counters, eligibility, manual kill switch

## Task 3 — Meeting to Scope (`http://localhost:8003`)
- `GET /health` -> service status + Task 1 reachability
- `GET /projects` & `POST /projects` -> project lifecycle + human-approved baseline tracking
- `POST /transcripts/analyze` -> run 5-agent workflow (staged transcript analysis -> Task 1 feasibility -> scope -> estimation -> proposal)
- `POST /proposals/{id}/approve` -> human approval that locks the scope version as the official baseline
- `POST /projects/{id}/followup` -> compare follow-up transcript against human-approved baseline, produce diff & updated estimates requiring human re-approval
