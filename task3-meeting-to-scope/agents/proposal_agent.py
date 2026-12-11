from __future__ import annotations

import uuid

from app.schemas import (
    ClientProposal,
    DeveloperTaskEstimate,
    EffortSummary,
    ScopeOfWork,
    TranscriptAnalysisOutput,
)


class ProposalAgent:
    """Agent 5: Generates a client-ready proposal and holds it in pending_human_approval."""

    def build_proposal(
        self,
        *,
        project_id: str,
        project_name: str,
        client_name: str,
        scope_version_id: str,
        analysis: TranscriptAnalysisOutput,
        scope: ScopeOfWork,
        tasks: list[DeveloperTaskEstimate],
        effort: EffortSummary,
    ) -> ClientProposal:
        proposal_id = f"prop_{uuid.uuid4().hex[:12]}"
        milestones = [
            "Milestone 1 (Week 1): Kickoff, credential handover, and open-question resolution.",
            "Milestone 2 (Weeks 2-3): Native Brilliant Directories configuration & custom integrations in staging.",
            "Milestone 3 (Final Week): Client UAT, DNS/SSL cutover, and admin documentation handover.",
            f"Client-stated target delivery expectation: {analysis.delivery_expectations}",
        ]

        task_rows = "\n".join(
            f"- **{t.task_id} ({t.category})**: {t.title} — Low: {t.low_hours}h | Likely: {t.likely_hours}h | High: {t.high_hours}h (Uncertainty: {t.uncertainty})"
            for t in tasks
        )

        md = f"""# Client Proposal — {project_name}
**Prepared for:** {client_name}  
**Proposal ID:** {proposal_id} | **Status:** PENDING HUMAN APPROVAL  

## 1. Executive Summary
{scope.project_objective}

## 2. Client Problem
{scope.current_problem}

## 3. Proposed Solution
{scope.proposed_solution}

## 4. Scope & Deliverables
{chr(10).join('- ' + d for d in scope.deliverables)}

## 5. Timeline & Milestones
{chr(10).join('- ' + m for m in milestones)}

## 6. Estimated Effort & Pricing Assumptions
- **Total Low:** {effort.total_low_hours} hours (\\${effort.estimated_low_usd:,.2f})
- **Total Likely:** {effort.total_likely_hours} hours (\\${effort.estimated_likely_usd:,.2f})
- **Total High:** {effort.total_high_hours} hours (\\${effort.estimated_high_usd:,.2f})
- **Note:** {effort.pricing_disclaimer}

### Developer Task Breakdown
{task_rows}

## 7. Client Responsibilities
{chr(10).join('- ' + r for r in scope.client_responsibilities)}

## 8. Exclusions & Dependencies
{chr(10).join('- ' + e for e in scope.exclusions + scope.assumptions_and_dependencies)}

## 9. Risks & Open Questions
{chr(10).join('- ' + q for q in scope.open_questions_and_risks)}

## 10. Approval Section
- [ ] Human Consultant Review Completed
- [ ] Client Signature & Baseline Acceptance
"""

        return ClientProposal(
            proposal_id=proposal_id,
            project_id=project_id,
            scope_version_id=scope_version_id,
            executive_summary=scope.project_objective,
            client_problem=scope.current_problem,
            proposed_solution=scope.proposed_solution,
            scope_and_deliverables=scope.deliverables,
            timeline_and_milestones=milestones,
            effort_summary=effort,
            client_responsibilities=scope.client_responsibilities,
            exclusions_and_dependencies=scope.exclusions + scope.assumptions_and_dependencies,
            risks_and_open_questions=scope.open_questions_and_risks,
            approval_status="pending_human_approval",
            proposal_markdown=md,
        )
