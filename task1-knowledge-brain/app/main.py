from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import db
from app.schemas import (
    CreateEscalationRequest,
    EscalationResponse,
    HealthResponse,
    IngestionRunRequest,
    IngestionRunResponse,
    IngestionStatusResponse,
    QueryRequest,
    QueryResponse,
    ResolveEscalationRequest,
    ResolveEscalationResponse,
)
from ingestion.scheduler import daily_scheduler
from ingestion.sitemap_crawler import ingestion_pipeline
from retrieval.rag import rag_engine


@asynccontextmanager
async def lifespan(_app: FastAPI):
    daily_scheduler.start()
    try:
        yield
    finally:
        daily_scheduler.stop()


app = FastAPI(
    title="AI Tech Consultant — Task 1: Knowledge Brain API",
    description="Crawls product documentation, indexes multimodal chunks in pgvector/SQLite, answers questions via grounded RAG, and manages human escalations.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root() -> dict[str, str]:
    return {"service": "task1-knowledge-brain", "status": "ok", "docs": "/docs", "health": "/health"}


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    stats = db.get_stats()
    return HealthResponse(
        status="ok",
        db_backend=db.backend,
        llm_provider="mock" if settings.use_mock_llm else "anthropic",
        embedding_provider=settings.embedding_provider,
        article_count=stats["articles"],
        active_article_count=stats["active_articles"],
        chunk_count=stats["chunks"],
        open_escalations=stats["open_escalations"],
    )


@app.post("/query", response_model=QueryResponse)
def query_knowledge_brain(payload: QueryRequest) -> QueryResponse:
    return rag_engine.answer_question(payload)


@app.post("/ingestion/run", response_model=IngestionRunResponse)
async def run_ingestion(payload: IngestionRunRequest) -> IngestionRunResponse:
    result = await ingestion_pipeline.run(
        sitemap_url=payload.sitemap_url,
        limit_pages=payload.limit_pages,
        resume=payload.resume,
        force_reprocess=payload.force_reprocess,
        analyze_images=payload.analyze_images,
    )
    return IngestionRunResponse(**result)


@app.get("/ingestion/status", response_model=IngestionStatusResponse)
def ingestion_status() -> IngestionStatusResponse:
    latest = db.get_latest_ingestion_job()
    stats = db.get_stats()
    return IngestionStatusResponse(
        latest_job=latest,
        totals={
            "articles": stats["articles"],
            "active_articles": stats["active_articles"],
            "chunks": stats["chunks"],
            "images": stats["images"],
        },
        scheduler_next_run=daily_scheduler.next_run_iso(),
    )


@app.get("/escalations", response_model=list[EscalationResponse])
def get_escalations() -> list[EscalationResponse]:
    return [EscalationResponse(**item) for item in db.list_escalations()]


@app.post("/escalations", response_model=EscalationResponse)
def create_escalation(payload: CreateEscalationRequest) -> EscalationResponse:
    created = db.create_escalation(
        question=payload.question,
        reason=payload.reason,
        caller_service=payload.caller_service,
        context=payload.context,
    )
    return EscalationResponse(**created)


@app.post("/escalations/{escalation_id}/resolve", response_model=ResolveEscalationResponse)
def resolve_escalation(escalation_id: str, payload: ResolveEscalationRequest) -> ResolveEscalationResponse:
    try:
        resolved = db.resolve_escalation(
            escalation_id=escalation_id,
            expert_name=payload.expert_name,
            approved_answer=payload.approved_answer,
            scope=payload.scope,
            review_notes=payload.review_notes,
        )
        return ResolveEscalationResponse(**resolved)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.delete("/escalations/{escalation_id}")
def delete_escalation(escalation_id: str) -> dict[str, Any]:
    try:
        db.delete_escalation(escalation_id)
        return {"deleted": True, "escalation_id": escalation_id}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
