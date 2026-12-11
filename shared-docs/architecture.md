# System Architecture — AI Tech Consultant

## Beginner-Friendly Overview

Think of the **AI Tech Consultant** like a consulting firm with three specialized desks that all share one trusted encyclopedia:

1. **Task 1 — Knowledge Brain (`task1-knowledge-brain`, Port 8001, Python/FastAPI)**  
   This is the **single source of truth** for product documentation (Brilliant Directories help center). It crawls the sitemap, reads HTML pages, understands UI screenshots using Claude Vision, splits articles into structured chunks, stores vectors in PostgreSQL (`pgvector`), and answers questions via `POST /query` with citations—or creates a human escalation if evidence is missing.

2. **Task 2 — Inbox Agent (`task2-inbox-agent`, Port 8002, TypeScript/Node.js)**  
   This is the **customer support & triage desk**. It reads incoming customer emails, classifies them (how-to, troubleshooting, refund, complaint, etc.), calls **Task 1's HTTP `POST /query` API** for grounded product facts, drafts a cautious reply with Claude, enforces human approval for risky categories, logs feedback, and tracks the **20-consecutive-approval autonomy rule**.

3. **Task 3 — Meeting to Scope of Work (`task3-meeting-to-scope`, Port 8003, Python/FastAPI)**  
   This is the **technical pre-sales & scoping team**. It ingests long meeting transcripts and runs a 5-agent workflow (Transcript Analyst -> Product Feasibility Agent -> Scope Agent -> Estimation Agent -> Proposal Agent). Crucially, the Feasibility Agent calls **Task 1's HTTP `POST /query` API** before recommending custom code. It also compares follow-up transcripts against the **human-approved baseline** to generate change reports.

4. **Frontend Dashboard (`frontend`, Port 5173, React + Vite + TypeScript)**  
   A clean 3-tab web interface connecting directly to Ports 8001, 8002, and 8003.

## Strict Service Boundary Rule

Task 2 and Task 3 **never** import Task 1's Python files, crawl pages, embed text, or query Task 1's vector tables directly. They always communicate over HTTP (`POST /query`, `POST /escalations`) using typed clients with timeouts, retries, and graceful degradation when Task 1 is unreachable.

```
[ React Dashboard (5173) ]
   |---> HTTP ---> [ Task 1: Knowledge Brain (8001) ] ---> [ PostgreSQL + pgvector (5432) ]
   |---> HTTP ---> [ Task 2: Inbox Agent (8002) ]     ---HTTP POST /query---> [ Task 1 (8001) ]
   |---> HTTP ---> [ Task 3: Meeting to Scope (8003) ]---HTTP POST /query---> [ Task 1 (8001) ]
```
