from __future__ import annotations

import uuid
from typing import Any

from agents.estimation_agent import EstimationAgent
from agents.feasibility_agent import ProductFeasibilityAgent
from agents.proposal_agent import ProposalAgent
from agents.scope_agent import ScopeAgent
from agents.transcript_analyst import TranscriptAnalystAgent
from app.knowledge_client import KnowledgeBrainHttpClient
from app.schemas import (
    ClientProposal,
    DeveloperTaskEstimate,
    EffortSummary,
    ScopeDiffReport,
    ScopeOfWork,
    StructuredRequirement,
    TranscriptAnalysisOutput,
)
from scope_diff.comparator import compare_against_approved_baseline


class MeetingToScopeOrchestrator:
    """Coordinates the 5 specialized agents from raw transcript to human-gated proposal."""

    def __init__(self, kb_client: KnowledgeBrainHttpClient | None = None) -> None:
        self.analyst = TranscriptAnalystAgent()
        self.feasibility = ProductFeasibilityAgent(kb_client)
        self.scope_agent = ScopeAgent()
        self.estimator = EstimationAgent()
        self.proposal_agent = ProposalAgent()

    def run_pipeline(
        self,
        *,
        project_id: str,
        project_name: str,
        client_name: str,
        transcript: str,
        version_number: int,
        hourly_rate_usd: float | None = None,
    ) -> dict[str, Any]:
        # Agent 1: Transcript Analyst
        analysis: TranscriptAnalysisOutput = self.analyst.run(transcript)
        # Agent 2: Product Feasibility Agent (calls Task 1 HTTP API)
        assessed_reqs: list[StructuredRequirement] = self.feasibility.assess_requirements(analysis.requirements)
        analysis.requirements = assessed_reqs
        # Agent 3: Scope Agent
        scope: ScopeOfWork = self.scope_agent.build_scope(
            project_name=project_name,
            client_name=client_name,
            analysis=analysis,
            requirements=assessed_reqs,
        )
        # Agent 4: Estimation Agent
        tasks, effort = self.estimator.estimate(assessed_reqs, hourly_rate_usd=hourly_rate_usd)
        scope_version_id = f"scv_{uuid.uuid4().hex[:12]}"
        # Agent 5: Proposal Agent
        proposal: ClientProposal = self.proposal_agent.build_proposal(
            project_id=project_id,
            project_name=project_name,
            client_name=client_name,
            scope_version_id=scope_version_id,
            analysis=analysis,
            scope=scope,
            tasks=tasks,
            effort=effort,
        )
        return {
            "scope_version_id": scope_version_id,
            "version_number": version_number,
            "analysis": analysis,
            "scope": scope,
            "tasks": tasks,
            "effort": effort,
            "proposal": proposal,
        }

    def run_followup(
        self,
        *,
        project_id: str,
        project_name: str,
        client_name: str,
        baseline_scope_version: dict[str, Any],
        followup_transcript: str,
        version_number: int,
        hourly_rate_usd: float | None = None,
    ) -> dict[str, Any]:
        if not baseline_scope_version.get("is_human_approved"):
            raise ValueError("Follow-up comparison requires a HUMAN-APPROVED baseline scope version.")

        result = self.run_pipeline(
            project_id=project_id,
            project_name=project_name,
            client_name=client_name,
            transcript=followup_transcript,
            version_number=version_number,
            hourly_rate_usd=hourly_rate_usd,
        )

        baseline_reqs = [StructuredRequirement(**r) for r in baseline_scope_version["requirements"]]
        baseline_delivery = baseline_scope_version.get("delivery_expectations", "")
        baseline_likely_hours = float(baseline_scope_version["effort"]["total_likely_hours"])

        diff: ScopeDiffReport = compare_against_approved_baseline(
            baseline_scope_version_id=baseline_scope_version["scope_version_id"],
            revised_scope_version_id=result["scope_version_id"],
            baseline_requirements=baseline_reqs,
            baseline_delivery=baseline_delivery,
            baseline_likely_hours=baseline_likely_hours,
            followup_requirements=result["analysis"].requirements,
            followup_delivery=result["analysis"].delivery_expectations,
            revised_likely_hours=result["effort"].total_likely_hours,
        )
        result["diff"] = diff
        return result
