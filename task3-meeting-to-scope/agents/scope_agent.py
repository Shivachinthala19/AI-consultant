from __future__ import annotations

from app.schemas import ScopeOfWork, StructuredRequirement, TranscriptAnalysisOutput


class ScopeAgent:
    """Agent 3: Transforms verified requirements into a structured Scope of Work with explicit vs assumed distinctions."""

    def build_scope(
        self,
        *,
        project_name: str,
        client_name: str,
        analysis: TranscriptAnalysisOutput,
        requirements: list[StructuredRequirement],
    ) -> ScopeOfWork:
        agreed: list[str] = []
        deliverables: list[str] = []
        exclusions: list[str] = [
            "Native iOS/Android mobile app development (unless explicitly scoped in a separate agreement).",
            "Third-party SaaS licensing fees (Stripe processing fees, Google Maps API usage, HubSpot/Okta subscriptions).",
        ]
        acceptance: list[str] = []

        for req in requirements:
            desc_l = req.description.lower()
            if "removed requirement" in desc_l:
                exclusions.append(f"Explicitly removed by client ({req.req_code}): {req.description}")
                continue
            if "out of scope" in desc_l or req.estimate_status == "out_of_scope":
                exclusions.append(f"Out of scope ({req.req_code}): {req.description}")
                continue

            req.acceptance_criteria = [
                f"{req.req_code}: Verified in staging environment against client sample data/accounts.",
                f"{req.req_code}: Signed off by {client_name} product owner without regressions.",
            ]
            agreed.append(
                f"[{req.req_code} | {req.origin} | {req.feasibility_classification}] {req.description} (Source: {req.transcript_source})"
            )
            deliverables.append(
                f"{req.req_code} — {req.feasibility_classification.replace('_', ' ').title()}: {req.description[:140]}"
            )
            acceptance.extend(req.acceptance_criteria)

        assumptions = [
            "[AI Assumption] Client will provide staging/admin credentials, DNS registrar access, and Stripe API keys within 3 business days of kickoff.",
            "[AI Assumption] Legacy CSV exports will follow UTF-8 formatting; malformed rows requiring manual cleanup are billed separately.",
            f"Target delivery expectation captured from transcript: {analysis.delivery_expectations}",
        ]
        if analysis.constraints:
            assumptions.extend([f"Transcript constraint: {c}" for c in analysis.constraints])

        client_resp = [
            f"{client_name} to designate a single technical point of contact for DNS, SSL, and payment gateway keys.",
            f"{client_name} to review and approve staging deliverables within 3 business days.",
            "Provide clean source data and test accounts prior to integration testing.",
        ]

        risks = list(analysis.contradictions) + list(analysis.missing_details) + list(analysis.open_questions)
        if not risks:
            risks = ["No unresolved blockers identified; confirm final acceptance criteria before kickoff."]

        return ScopeOfWork(
            project_objective=f"Deliver {project_name} for {client_name} on Brilliant Directories using native configuration first and isolated custom work only where verified necessary.",
            current_problem="Manual spreadsheet/PDF workflows and disconnected member billing create operational overhead and outdated listings.",
            agreed_requirements=agreed,
            proposed_solution=(
                "Configure native Brilliant Directories modules (payments, domains, imports, post types, spam protection) "
                "verified via Knowledge Brain, and isolate custom API integrations behind explicit technical specifications."
            ),
            deliverables=deliverables,
            exclusions=list(dict.fromkeys(exclusions)),
            assumptions_and_dependencies=assumptions,
            acceptance_criteria=acceptance,
            client_responsibilities=client_resp,
            open_questions_and_risks=list(dict.fromkeys(risks)),
        )
