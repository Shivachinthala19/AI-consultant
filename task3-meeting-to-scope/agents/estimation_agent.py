from __future__ import annotations

from app.config import settings
from app.schemas import DeveloperTaskEstimate, EffortSummary, StructuredRequirement


class EstimationAgent:
    """Agent 4: Breaks deliverables into practical developer tasks with 3-point estimates."""

    def estimate(
        self,
        requirements: list[StructuredRequirement],
        hourly_rate_usd: float | None = None,
    ) -> tuple[list[DeveloperTaskEstimate], EffortSummary]:
        rate = hourly_rate_usd or settings.default_hourly_rate_usd
        tasks: list[DeveloperTaskEstimate] = []
        active_reqs = [
            r
            for r in requirements
            if r.estimate_status != "out_of_scope" and "removed requirement" not in r.description.lower()
        ]

        unclear_codes = [r.req_code for r in active_reqs if r.status == "unclear" or r.feasibility_classification == "needs_clarification"]
        config_codes = [r.req_code for r in active_reqs if r.feasibility_classification == "existing_configuration"]
        custom_codes = [
            r.req_code
            for r in active_reqs
            if r.feasibility_classification in {"existing_feature_with_limitations", "potential_custom_development"}
        ]

        # 1. Requirements clarification
        tasks.append(
            DeveloperTaskEstimate(
                task_id="TSK-01",
                category="Requirements clarification",
                title="Confirm open questions, credentials, and unclear requirement boundaries",
                related_req_codes=unclear_codes or [r.req_code for r in active_reqs[:2]],
                low_hours=2.0,
                likely_hours=4.0 + (2.0 * len(unclear_codes)),
                high_hours=6.0 + (4.0 * len(unclear_codes)),
                reasoning="Includes kickoff alignment, verifying unconfirmed KB findings, and locking acceptance criteria.",
                assumptions=["Client stakeholders are available within 48 hours."],
                dependencies=[],
                uncertainty="high" if unclear_codes else "low",
            )
        )

        # 2. Technical design & configuration
        if config_codes or active_reqs:
            n_cfg = max(1, len(config_codes))
            tasks.append(
                DeveloperTaskEstimate(
                    task_id="TSK-02",
                    category="Technical design",
                    title="Configure native Brilliant Directories modules (payments, domains, permissions, spam)",
                    related_req_codes=config_codes,
                    low_hours=2.0 * n_cfg,
                    likely_hours=3.5 * n_cfg,
                    high_hours=5.5 * n_cfg,
                    reasoning="Native platform configuration verified via Knowledge Brain reduces custom engineering.",
                    assumptions=["Client provides Stripe keys, DNS registrar access, and reCAPTCHA keys."],
                    dependencies=["TSK-01"],
                    uncertainty="low",
                )
            )

        # 3. Backend / Integration / Frontend custom work
        if custom_codes:
            n_cust = len(custom_codes)
            tasks.append(
                DeveloperTaskEstimate(
                    task_id="TSK-03",
                    category="Backend development",
                    title="Implement custom API webhooks, validation endpoints, and data mapping",
                    related_req_codes=custom_codes,
                    low_hours=6.0 * n_cust,
                    likely_hours=10.0 * n_cust,
                    high_hours=18.0 * n_cust,
                    reasoning="Custom middleware/API work carries higher variance until external API schemas are tested.",
                    assumptions=["External API sandbox credentials and rate limits are documented."],
                    dependencies=["TSK-01", "TSK-02"],
                    uncertainty="high",
                )
            )
            tasks.append(
                DeveloperTaskEstimate(
                    task_id="TSK-04",
                    category="Integration",
                    title="Connect external services (CRM/SSO/licensing API) and error retry handlers",
                    related_req_codes=custom_codes,
                    low_hours=4.0 * n_cust,
                    likely_hours=7.0 * n_cust,
                    high_hours=12.0 * n_cust,
                    reasoning="Covers auth handshake, webhook retries, and failure alerting.",
                    dependencies=["TSK-03"],
                    uncertainty="high",
                )
            )

        # 4. Frontend polish
        tasks.append(
            DeveloperTaskEstimate(
                task_id="TSK-05",
                category="Frontend development",
                title="Adjust directory widgets, signup forms, and responsive member views",
                related_req_codes=[r.req_code for r in active_reqs[:3]],
                low_hours=3.0,
                likely_hours=5.0,
                high_hours=9.0,
                reasoning="UI adjustments for forms, badges, and search widgets.",
                dependencies=["TSK-02"],
                uncertainty="medium",
            )
        )

        # 5. Testing, Deployment, Documentation
        tasks.append(
            DeveloperTaskEstimate(
                task_id="TSK-06",
                category="Testing",
                title="End-to-end QA, staging checkout/DNS verification, and UAT support",
                related_req_codes=[r.req_code for r in active_reqs],
                low_hours=4.0,
                likely_hours=6.0 + (1.0 * len(active_reqs)),
                high_hours=10.0 + (2.0 * len(active_reqs)),
                reasoning="Covers sandbox Stripe transactions, CSV test imports, and UAT sign-off.",
                dependencies=["TSK-05"],
                uncertainty="medium",
            )
        )
        tasks.append(
            DeveloperTaskEstimate(
                task_id="TSK-07",
                category="Deployment",
                title="Production DNS cutover, SSL verification, and post-launch monitoring",
                related_req_codes=[],
                low_hours=2.0,
                likely_hours=3.5,
                high_hours=6.0,
                reasoning="DNS cutover buffer accounts for registrar TTL propagation.",
                dependencies=["TSK-06"],
                uncertainty="low",
            )
        )
        tasks.append(
            DeveloperTaskEstimate(
                task_id="TSK-08",
                category="Documentation",
                title="Admin handover runbook and operator walkthrough guide",
                related_req_codes=[],
                low_hours=2.0,
                likely_hours=3.0,
                high_hours=4.5,
                reasoning="Runbook for recurring admin tasks and escalation procedures.",
                dependencies=["TSK-07"],
                uncertainty="low",
            )
        )

        total_low = round(sum(t.low_hours for t in tasks), 2)
        total_likely = round(sum(t.likely_hours for t in tasks), 2)
        total_high = round(sum(t.high_hours for t in tasks), 2)

        summary = EffortSummary(
            total_low_hours=total_low,
            total_likely_hours=total_likely,
            total_high_hours=total_high,
            hourly_rate_usd=rate,
            estimated_low_usd=round(total_low * rate, 2),
            estimated_likely_usd=round(total_likely * rate, 2),
            estimated_high_usd=round(total_high * rate, 2),
            pricing_disclaimer=(
                f"ESTIMATE ONLY (configurable rate ${rate:.2f}/hr). Not an approved commercial quote; "
                "requires formal human review and resolution of unclear requirements before binding commitment."
            ),
        )
        return tasks, summary
