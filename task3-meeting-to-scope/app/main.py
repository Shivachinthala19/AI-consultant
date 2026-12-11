from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from agents.orchestrator import MeetingToScopeOrchestrator
from app.config import settings
from app.db import Task3Store
from app.knowledge_client import KnowledgeBrainHttpClient
from app.schemas import AnalyzeTranscriptRequest, ApprovalRequest, FollowupTranscriptRequest
from transcripts.loader import load_sample_transcripts


app = FastAPI(
    title="AI Tech Consultant — Task 3: Meeting to Scope of Work API",
    description="Multi-agent transcript analysis, Task 1 feasibility verification, SOW generation, 3-point estimation, and baseline-checked follow-up diffs.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

store = Task3Store()
kb_client = KnowledgeBrainHttpClient()
orchestrator = MeetingToScopeOrchestrator(kb_client)


@app.get("/")
def root() -> dict[str, str]:
    return {"service": "task3-meeting-to-scope", "status": "ok", "docs": "/docs", "health": "/health"}


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "service": "task3-meeting-to-scope",
        "llm_provider": "mock" if settings.use_mock_llm else "anthropic",
        "knowledge_brain_url": settings.task1_base_url,
        "knowledge_brain_reachable": kb_client.check_health(),
        "projects_count": len(store.projects),
    }


@app.get("/transcripts/samples")
def list_sample_transcripts() -> dict[str, str]:
    return load_sample_transcripts()


@app.get("/projects")
def list_projects() -> list[dict]:
    return list(store.projects.values())


@app.post("/transcripts/analyze")
def analyze_transcript(payload: AnalyzeTranscriptRequest) -> dict:
    proj = store.get_or_create_project(payload.project_id, payload.project_name, payload.client_name)
    next_ver = len(proj["scope_versions"]) + 1
    result = orchestrator.run_pipeline(
        project_id=proj["project_id"],
        project_name=proj["name"],
        client_name=proj["client_name"],
        transcript=payload.transcript,
        version_number=next_ver,
        hourly_rate_usd=payload.hourly_rate_usd,
    )
    saved = store.save_run(
        project_id=proj["project_id"],
        meeting_title=payload.meeting_title,
        is_followup=False,
        raw_transcript=payload.transcript,
        pipeline_result=result,
    )
    return {
        "project": store.projects[proj["project_id"]],
        "meeting_id": saved["meeting_id"],
        "analysis": result["analysis"].model_dump(),
        "scope_version": saved["scope_version"],
        "proposal": saved["proposal"],
    }


@app.post("/proposals/{proposal_id}/approve")
def approve_proposal(proposal_id: str, payload: ApprovalRequest) -> dict:
    try:
        return store.approve_proposal(
            proposal_id=proposal_id,
            action=payload.action,
            reviewer_name=payload.reviewer_name,
            notes=payload.notes,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/projects/{project_id}/followup")
def process_followup(project_id: str, payload: FollowupTranscriptRequest) -> dict:
    try:
        baseline = store.get_approved_baseline(project_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if baseline is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Cannot compare follow-up meeting: this project does not yet have a HUMAN-APPROVED baseline proposal. "
                "Approve the initial proposal first."
            ),
        )

    proj = store.projects[project_id]
    next_ver = len(proj["scope_versions"]) + 1
    result = orchestrator.run_followup(
        project_id=project_id,
        project_name=proj["name"],
        client_name=proj["client_name"],
        baseline_scope_version=baseline,
        followup_transcript=payload.transcript,
        version_number=next_ver,
        hourly_rate_usd=payload.hourly_rate_usd,
    )
    saved = store.save_run(
        project_id=project_id,
        meeting_title=payload.meeting_title,
        is_followup=True,
        raw_transcript=payload.transcript,
        pipeline_result=result,
    )
    return {
        "project": store.projects[project_id],
        "meeting_id": saved["meeting_id"],
        "analysis": result["analysis"].model_dump(),
        "scope_version": saved["scope_version"],
        "proposal": saved["proposal"],
        "diff": result["diff"].model_dump(),
    }
