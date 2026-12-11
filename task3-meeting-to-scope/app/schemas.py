from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class TranscriptSection(BaseModel):
    section_index: int
    speaker_list: list[str] = Field(default_factory=list)
    start_timestamp: str = ""
    end_timestamp: str = ""
    text: str


class StructuredRequirement(BaseModel):
    req_code: str
    description: str
    transcript_source: str
    status: Literal["confirmed", "unclear", "disputed"]
    priority: Literal["must_have", "should_have", "nice_to_have"]
    origin: Literal["client_explicit", "ai_assumption"] = "client_explicit"
    feasibility_classification: Literal[
        "existing_configuration",
        "existing_feature_with_limitations",
        "potential_custom_development",
        "needs_clarification",
    ] = "needs_clarification"
    existing_product_solution: str = ""
    kb_sources: list[dict[str, Any]] = Field(default_factory=list)
    escalation_id: Optional[str] = None
    acceptance_criteria: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    estimate_status: Literal["estimated", "pending_clarification", "out_of_scope"] = "estimated"


class TranscriptAnalysisOutput(BaseModel):
    sections: list[TranscriptSection]
    requirements: list[StructuredRequirement]
    decisions: list[str]
    constraints: list[str]
    contradictions: list[str]
    missing_details: list[str]
    open_questions: list[str]
    delivery_expectations: str = ""


class ScopeOfWork(BaseModel):
    project_objective: str
    current_problem: str
    agreed_requirements: list[str]
    proposed_solution: str
    deliverables: list[str]
    exclusions: list[str]
    assumptions_and_dependencies: list[str]
    acceptance_criteria: list[str]
    client_responsibilities: list[str]
    open_questions_and_risks: list[str]


class DeveloperTaskEstimate(BaseModel):
    task_id: str
    category: Literal[
        "Requirements clarification",
        "Technical design",
        "Backend development",
        "Frontend development",
        "Integration",
        "Testing",
        "Deployment",
        "Documentation",
    ]
    title: str
    related_req_codes: list[str] = Field(default_factory=list)
    low_hours: float
    likely_hours: float
    high_hours: float
    reasoning: str
    assumptions: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    uncertainty: Literal["low", "medium", "high"] = "medium"


class EffortSummary(BaseModel):
    total_low_hours: float
    total_likely_hours: float
    total_high_hours: float
    hourly_rate_usd: float
    estimated_low_usd: float
    estimated_likely_usd: float
    estimated_high_usd: float
    pricing_disclaimer: str


class ClientProposal(BaseModel):
    proposal_id: str
    project_id: str
    scope_version_id: str
    executive_summary: str
    client_problem: str
    proposed_solution: str
    scope_and_deliverables: list[str]
    timeline_and_milestones: list[str]
    effort_summary: EffortSummary
    client_responsibilities: list[str]
    exclusions_and_dependencies: list[str]
    risks_and_open_questions: list[str]
    approval_status: Literal["pending_human_approval", "approved", "rejected"] = "pending_human_approval"
    approved_by: Optional[str] = None
    approval_notes: str = ""
    proposal_markdown: str = ""


class ScopeDiffReport(BaseModel):
    baseline_scope_version_id: str
    revised_scope_version_id: str
    added_requirements: list[str]
    modified_requirements: list[str]
    removed_requirements: list[str]
    out_of_scope_requests: list[str]
    changed_delivery_expectations: list[str]
    old_likely_hours: float
    new_likely_hours: float
    delta_likely_hours: float
    summary: str


class AnalyzeTranscriptRequest(BaseModel):
    project_id: Optional[str] = None
    project_name: str = Field(..., min_length=2, max_length=200)
    client_name: str = Field(..., min_length=2, max_length=200)
    meeting_title: str = Field(default="Discovery Meeting", min_length=2, max_length=200)
    transcript: str = Field(..., min_length=30)
    hourly_rate_usd: Optional[float] = Field(default=None, ge=25, le=1000)


class FollowupTranscriptRequest(BaseModel):
    meeting_title: str = Field(default="Follow-up Alignment Meeting", min_length=2, max_length=200)
    transcript: str = Field(..., min_length=30)
    hourly_rate_usd: Optional[float] = Field(default=None, ge=25, le=1000)


class ApprovalRequest(BaseModel):
    action: Literal["approve", "reject"]
    reviewer_name: str = Field(..., min_length=2, max_length=120)
    notes: str = Field(default="", max_length=1000)
