from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, field_validator


class SourceCitation(BaseModel):
    article_id: str
    title: str
    url: str
    section: str = ""
    score: float
    snippet: str


class ImageReference(BaseModel):
    image_url: str
    article_url: str
    alt_text: str = ""
    visual_description: str = ""
    uncertainty: str = ""


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=15)
    retrieval_mode: Optional[Literal["semantic", "keyword", "hybrid"]] = None
    caller_service: str = Field(default="direct-user", max_length=64)
    caller_context: dict[str, Any] = Field(default_factory=dict)

    @field_validator("question")
    @classmethod
    def strip_question(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("Question must contain at least 3 non-whitespace characters.")
        return cleaned


class QueryResponse(BaseModel):
    query_id: str
    answer: str
    status: Literal["answered", "insufficient_evidence"]
    sources: list[SourceCitation] = Field(default_factory=list)
    confidence: Optional[float] = Field(
        default=None,
        description="Calibrated confidence in [0, 1] when evidence is sufficient; null when insufficient or uncalibrated.",
    )
    needs_human: bool
    escalation_id: Optional[str] = None
    image_references: list[ImageReference] = Field(default_factory=list)
    retrieval_mode_used: str = "hybrid"
    model_used: str = ""


class IngestionRunRequest(BaseModel):
    sitemap_url: Optional[str] = None
    limit_pages: Optional[int] = Field(default=15, ge=1, le=5000)
    resume: bool = True
    force_reprocess: bool = False
    analyze_images: bool = True


class IngestionRunResponse(BaseModel):
    job_id: str
    status: Literal["completed", "partial", "failed"]
    added: int
    updated: int
    removed: int
    failed: int
    unchanged: int
    processed: int
    errors: list[dict[str, str]] = Field(default_factory=list)


class IngestionStatusResponse(BaseModel):
    latest_job: Optional[dict[str, Any]] = None
    totals: dict[str, int]
    scheduler_next_run: Optional[str] = None


class CreateEscalationRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=2000)
    reason: str = Field(..., min_length=3, max_length=1000)
    caller_service: str = Field(default="manual", max_length=64)
    context: dict[str, Any] = Field(default_factory=dict)


class EscalationResponse(BaseModel):
    escalation_id: str
    question: str
    reason: str
    caller_service: str
    status: str
    created_at: str
    resolved_at: Optional[str] = None
    versions: list[dict[str, Any]] = Field(default_factory=list)


class ResolveEscalationRequest(BaseModel):
    expert_name: str = Field(..., min_length=2, max_length=120)
    approved_answer: str = Field(..., min_length=5, max_length=8000)
    scope: Literal["global_doc_gap", "customer_specific"] = "customer_specific"
    review_notes: str = Field(default="", max_length=1000)


class ResolveEscalationResponse(BaseModel):
    escalation_id: str
    version_number: int
    status: str
    scope: str
    generalizable: bool
    expert_name: str


class HealthResponse(BaseModel):
    status: str
    db_backend: str
    llm_provider: str
    embedding_provider: str
    article_count: int
    active_article_count: int
    chunk_count: int
    open_escalations: int
