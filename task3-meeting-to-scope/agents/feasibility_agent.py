from __future__ import annotations

import re

from app.knowledge_client import KnowledgeBrainHttpClient
from app.schemas import StructuredRequirement


class ProductFeasibilityAgent:
    """
    Agent 2: Checks every requirement against Task 1 Knowledge Brain over HTTP
    BEFORE recommending custom development.
    Missing results never prove a feature does not exist -> escalates for expert review.
    """

    def __init__(self, kb_client: KnowledgeBrainHttpClient | None = None) -> None:
        self.kb_client = kb_client or KnowledgeBrainHttpClient()

    def assess_requirements(self, requirements: list[StructuredRequirement]) -> list[StructuredRequirement]:
        assessed: list[StructuredRequirement] = []
        for req in requirements:
            desc_l = req.description.lower()
            if "removed requirement" in desc_l or "out of scope" in desc_l or "mobile app" in desc_l:
                req.feasibility_classification = "needs_clarification"
                req.existing_product_solution = (
                    "Marked as removed or potential out-of-scope item; verify against approved baseline."
                )
                req.estimate_status = "out_of_scope" if "out of scope" in desc_l or "mobile app" in desc_l else "estimated"
                assessed.append(req)
                continue

            kb_res = self.kb_client.query_feature(
                f"Does Brilliant Directories natively support: {req.description}",
                req_code=req.req_code,
            )

            if not kb_res.get("available"):
                req.feasibility_classification = "needs_clarification"
                req.existing_product_solution = (
                    f"Knowledge Brain unavailable ({kb_res.get('error', 'unreachable')}). Cannot verify native feature; expert check required."
                )
                req.estimate_status = "pending_clarification"
                assessed.append(req)
                continue

            data = kb_res["data"]
            sources = data.get("sources", [])
            req.kb_sources = sources
            req.escalation_id = data.get("escalation_id")

            if data.get("status") == "answered" and not data.get("needs_human"):
                if re.search(r"\b(two-way|custom|rest api|external|license verification|sso|saml|okta)\b", desc_l):
                    req.feasibility_classification = "existing_feature_with_limitations"
                    req.existing_product_solution = (
                        f"Related native capability documented ({sources[0]['title'] if sources else 'KB'}), "
                        "but custom middleware/API bridge likely needed for full client workflow."
                    )
                else:
                    req.feasibility_classification = "existing_configuration"
                    req.existing_product_solution = data.get("answer", "")[:350]
                req.estimate_status = "estimated"
            else:
                # Missing search result does NOT prove a feature does not exist -> escalate!
                if not req.escalation_id:
                    req.escalation_id = self.kb_client.create_escalation(
                        question=f"Feasibility check for {req.req_code}: {req.description}",
                        reason="Knowledge Brain returned insufficient evidence during Meeting-to-Scope feasibility check.",
                        req_code=req.req_code,
                    )
                if re.search(r"\b(custom|api|sync|sso|saml|license verification|webhook)\b", desc_l):
                    req.feasibility_classification = "potential_custom_development"
                    req.existing_product_solution = (
                        "No native documentation confirmed in Knowledge Brain; flagged as potential custom development pending expert verification."
                    )
                else:
                    req.feasibility_classification = "needs_clarification"
                    req.existing_product_solution = (
                        "Missing search result does not prove the feature is absent; escalated for expert confirmation."
                    )
                req.estimate_status = "pending_clarification"

            assessed.append(req)

        return assessed
