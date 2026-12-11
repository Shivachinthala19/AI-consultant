# 10-Minute Demo Video Plan

**Total Duration:** 9 minutes 30 seconds (strictly under 10 minutes)

## 0:00 – 0:30 (On Camera — Mandatory Intro)
- Introduce yourself on camera and state the problem: consulting/support teams need one verified Knowledge Brain powering both customer email replies and project scoping without hallucinating features or making unauthorized refund/pricing commitments.
- Show the 3-service architecture slide (`shared-docs/architecture.md`): Task 1 (FastAPI + pgvector, Port 8001), Task 2 (TypeScript/Express, Port 8002), Task 3 (FastAPI 5-Agent Pipeline, Port 8003), and React Dashboard (Port 5173).

## 0:30 – 3:00 (Task 1 — Knowledge Brain)
- Open **Screen 1: Knowledge Chat** (`http://localhost:5173`).
- Click **Run Sitemap Sync (15 pages)** and show real ingestion stats (`added`, `updated`, `unchanged`, `failed`).
- Ask a grounded question: *"How do I connect Stripe payment keys?"* -> show cited article URL, calibrated confidence, and screenshot reference with uncertainty metadata.
- Ask an unsupported question: *"How do I deploy on self-hosted Kubernetes?"* -> show `insufficient_evidence`, `needs_human = true`, and automatic escalation creation. Resolve the escalation as an expert (`customer_specific` vs `global_doc_gap`) and show version history.

## 3:00 – 5:45 (Task 2 — Inbox Agent)
- Switch to **Screen 2: Inbox Agent**.
- Click **Seed 8 Samples** -> show Task 2 calling Task 1 `POST /query` over HTTP.
- Open a **Refund or cancellation** email -> show `risk: high`, mandatory human approval guardrail, and no refund promise.
- Open a **How-to** email -> edit the draft reply, enter a feedback reason, click **Save Edit & Simulate Send** -> show the `SIMULATED` send label, feedback log entry, and the **20-consecutive-approval counter** resetting to `0`.
- Demonstrate toggling the manual kill switch and prompt version rollback.

## 5:45 – 8:30 (Task 3 — Meeting to Scope & Genuine Failure Case)
- Switch to **Screen 3: Meeting to Scope**.
- Load `meeting_01_discovery` and run the 5-agent pipeline -> show extracted requirements with transcript timestamps (`client_explicit`), Task 1 feasibility classifications (`existing_configuration` vs `existing_feature_with_limitations`), and 3-point estimates.
- **Genuine Failure Case Demonstration (Required):**
  1. First, try clicking **Compare Follow-up vs Approved Baseline** *before* approving the proposal -> demonstrate the intentional **HTTP 409 Conflict** safety block (*"Cannot compare follow-up meeting: this project does not yet have a HUMAN-APPROVED baseline proposal"*).
  2. Next, show what happens when Task 1 is stopped (or simulate KB unavailable): Task 3 gracefully degrades to `needs_clarification` instead of guessing native features.
- Now click **Approve Proposal & Lock Baseline**, then run `meeting_02_followup_scope_change` -> show the Change Report (modified USD/CAD currency, removed HubSpot sync, added Events & Okta SSO, out-of-scope mobile app, timeline shortened 6w -> 4w) and updated effort delta.

## 8:30 – 9:30 (Wrap-up & Evaluation Summary)
- Show terminal output of `pytest` (Tasks 1 & 3), `vitest` (Task 2), and `EVALS.md` metrics.
- Summarize key trade-offs and next steps (Voyage neural embeddings + live PostgreSQL `pgvector` Docker deployment).
