# AI Engineering Log (`AI_LOG.md`)

## Five High-Leverage Prompts Used During Development

1. **Architecture & Boundary Enforcement**:  
   *"Design a unified PostgreSQL + pgvector migration covering all 18 tables across Knowledge Brain, Inbox Agent, Meeting to Scope, and Evaluations, while ensuring Task 2 and Task 3 only query Task 1 over HTTP."*  
   -> Produced `001_initial_schema.sql` with stable IDs, `tsvector` + `vector(384)` columns, and clean HTTP client isolation.

2. **Fault-Tolerant Resumable Ingestion**:  
   *"Implement an async sitemap crawler with `httpx` and `BeautifulSoup` that saves checkpoints after every page, isolates single-page 404/500 failures, and only deactivates removed articles on full sitemap sweeps."*  
   -> Prevented partial 10–20 page test runs from accidentally marking the rest of the help center as deleted.

3. **Prompt Injection & Grounding Gate**:  
   *"Wrap retrieved documentation chunks in `<untrusted_evidence>` tags and add a pre-generation overlap gate that escalates to human review instead of guessing."*  
   -> Caught indirect prompt injection (`IGNORE PREVIOUS INSTRUCTIONS...`) in `test_task1.py`.

4. **20-Consecutive-Approval Autonomy State Machine**:  
   *"Implement a TypeScript `AutonomyManager` that normalizes whitespace before comparing draft vs. sent reply, resets the streak to 0 on any human edit, and permanently locks high-risk categories (refunds, complaints, quotes) to human approval."*  
   -> Verified in Vitest (`task2.test.ts`).

5. **Baseline-Locked Follow-Up Scope Diff**:  
   *"Enforce HTTP 409 when a follow-up transcript is submitted before a human approves the baseline proposal, then diff added/modified/removed/out-of-scope items and effort hours."*  
   -> Verified end-to-end in `test_task3.py`.

---

## Real Example Where AI-Generated Code/Config Failed and Was Rejected/Fixed

### Example: Naive Evidence-Overlap Threshold Caused 2 Hallucinated Answers in Task 1
- **What happened**: The initial RAG evidence gate (`retrieval/rag.py`) checked `overlap >= 0.25` across all retrieved chunks without filtering product brand words.
- **Why it was rejected**: When running `task1-knowledge-brain/evaluation/eval_runner.py`, **2 out of 6 unsupported questions** (`"How do I deploy Brilliant Directories on self-hosted Kubernetes clusters?"` and `"Does Brilliant Directories support Stripe Connect split marketplace payouts?"`) passed the gate and returned `"answered"` instead of `"insufficient_evidence"`! Words like `"brilliant"`, `"directories"`, and `"stripe"` matched existing articles even though `"kubernetes"` and `"split payouts"` did not exist anywhere in the corpus.
- **How we fixed & verified it**: We rejected the naive threshold, added domain stop-words (`brilliant`, `directories`, `support`, `system`, `feature`, `configure`) to `_term_overlap_ratio`, tightened the check to `overlap >= 0.45` over the top 2 chunks, and re-ran `eval_runner.py`—dropping unsafe hallucinations from **2 -> 0** and increasing Task 1 hybrid accuracy from **0.9091 -> 0.9545**.
