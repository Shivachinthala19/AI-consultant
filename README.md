# AI Tech Consultant

A connected 3-module AI consulting platform built around a single grounded documentation source of truth (**Knowledge Brain**), an **Inbox Agent** (TypeScript), a **Meeting-to-Scope Multi-Agent Pipeline** (Python), and a unified **React Dashboard**.

## Architecture at a Glance

- **Task 1 — Knowledge Brain (`task1-knowledge-brain`, Port `8001`, Python/FastAPI)**: Crawls `https://support.brilliantdirectories.com/support/sitemap.xml`, extracts clean articles & tables, analyzes screenshots with Claude Vision, chunks & embeds into PostgreSQL + `pgvector` (with SQLite fallback for zero-setup dev), serves grounded RAG via `POST /query`, manages versioned human escalations, and schedules daily syncs with APScheduler.
- **Task 2 — Inbox Agent (`task2-inbox-agent`, Port `8002`, TypeScript/Express)**: Classifies customer emails into 7 categories, calls Task 1 `POST /query` over HTTP, drafts safe replies with Claude + Zod validation, provides a human review workflow (simulated delivery), logs feedback clusters & versioned prompt rollbacks, and enforces the 20-consecutive-approval autonomy rule with high-risk human locks.
- **Task 3 — Meeting to Scope (`task3-meeting-to-scope`, Port `8003`, Python/FastAPI)**: Splits long transcripts into speaker/timestamp sections, runs 5 specialized agents (Analyst -> Feasibility via Task 1 HTTP -> Scope -> 3-Point Estimator -> Proposal), enforces human baseline approval, and computes follow-up scope diffs against the approved baseline.
- **Frontend Dashboard (`frontend`, Port `5173`, React/Vite)**: 3-tab UI for Knowledge Chat, Inbox Agent, and Meeting to Scope.

## Prerequisites

- **Python** `3.11+` (tested on `3.13.6`)
- **Node.js** `20+` and **npm** (tested on Node `v24.12.0`, npm `11.6.2`)
- **Docker Desktop** (optional, for PostgreSQL 16 + `pgvector`)
- **Anthropic API Key** (`ANTHROPIC_API_KEY`) for live Claude calls (or `LLM_PROVIDER=mock` for offline testing)

## Setup & Configuration

1. Copy `.env.example` to `.env` in `ai-tech-consultant/`:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Add your `ANTHROPIC_API_KEY` in `.env` (or keep `LLM_PROVIDER=mock` for offline deterministic mode).
3. *(Optional, for PostgreSQL + pgvector)* Start the database container and set `DATABASE_URL=postgresql://postgres:postgres@localhost:5432/ai_tech_consultant`:
   ```powershell
   docker compose up -d postgres
   ```
4. Install dependencies per service:
   ```powershell
   cd task1-knowledge-brain; pip install -r requirements.txt
   cd ..\task2-inbox-agent; npm install
   cd ..\task3-meeting-to-scope; pip install -r requirements.txt
   cd ..\frontend; npm install
   ```

## Run Commands (4 Separate Terminals)

```powershell
# Terminal 1 — Task 1: Knowledge Brain (Port 8001)
cd task1-knowledge-brain; uvicorn app.main:app --host 0.0.0.0 --port 8001

# Terminal 2 — Task 2: Inbox Agent (Port 8002)
cd task2-inbox-agent; npm start

# Terminal 3 — Task 3: Meeting to Scope (Port 8003)
cd task3-meeting-to-scope; uvicorn app.main:app --host 0.0.0.0 --port 8003

# Terminal 4 — Frontend Dashboard (Port 5173)
cd frontend; npm run dev
```

Open `http://localhost:5173` in your browser.

## Test & Evaluation Commands

```powershell
cd task1-knowledge-brain; python -m pytest tests/test_task1.py -v; python evaluation/eval_runner.py
cd ..\task2-inbox-agent; npm run build; npm test; npm run eval
cd ..\task3-meeting-to-scope; python -m pytest tests/test_task3.py -v; python evaluation/eval_runner.py
```
