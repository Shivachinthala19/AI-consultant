from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import httpx

TASK3_ROOT = Path(__file__).resolve().parents[1]
if str(TASK3_ROOT) not in sys.path:
    sys.path.insert(0, str(TASK3_ROOT))

from agents.orchestrator import MeetingToScopeOrchestrator
from app.knowledge_client import KnowledgeBrainHttpClient
from transcripts.loader import load_sample_transcripts


def mock_kb(available: bool = True) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if not available:
            return httpx.Response(503, text="KB Offline")
        if request.url.path == "/query":
            body = request.read().decode("utf-8").lower()
            if any(k in body for k in ["stripe", "domain", "csv", "recaptcha", "badge", "maps", "events"]):
                return httpx.Response(
                    200,
                    json={
                        "query_id": "q1",
                        "answer": "Native BD configuration.",
                        "status": "answered",
                        "sources": [{"article_id": "a1", "title": "BD Docs", "url": "https://support.brilliantdirectories.com/a1", "section": "Main", "score": 0.85, "snippet": "..."}],
                        "confidence": 0.85,
                        "needs_human": False,
                        "image_references": [],
                    },
                )
            return httpx.Response(
                200,
                json={
                    "query_id": "q_miss",
                    "answer": "Insufficient evidence.",
                    "status": "insufficient_evidence",
                    "sources": [],
                    "confidence": None,
                    "needs_human": True,
                    "escalation_id": "esc_eval",
                    "image_references": [],
                },
            )
        if request.url.path == "/escalations":
            return httpx.Response(200, json={"escalation_id": "esc_eval_2"})
        return httpx.Response(200, json={"status": "ok"})

    return httpx.MockTransport(handler)


def run_evaluation() -> dict:
    samples = load_sample_transcripts()
    configs = [
        {"name": "kb_connected_5_agent", "kb_available": True},
        {"name": "kb_unavailable_ablation", "kb_available": False},
    ]

    summary: dict[str, dict] = {}
    for cfg in configs:
        kb = KnowledgeBrainHttpClient("http://mock-kb", transport=mock_kb(cfg["kb_available"]))
        orch = MeetingToScopeOrchestrator(kb)

        t0 = time.perf_counter()
        r1 = orch.run_pipeline(
            project_id="p_eval_1",
            project_name="Acme Directory",
            client_name="Acme",
            transcript=samples["meeting_01_discovery"],
            version_number=1,
        )
        r3 = orch.run_pipeline(
            project_id="p_eval_2",
            project_name="Clinician Portal",
            client_name="Regional Health",
            transcript=samples["meeting_03_portal_onboarding"],
            version_number=1,
        )
        baseline_scope = {
            "scope_version_id": r1["scope_version_id"],
            "is_human_approved": True,
            "delivery_expectations": r1["analysis"].delivery_expectations,
            "requirements": [x.model_dump() for x in r1["analysis"].requirements],
            "effort": r1["effort"].model_dump(),
        }
        r2 = orch.run_followup(
            project_id="p_eval_1",
            project_name="Acme Directory",
            client_name="Acme",
            baseline_scope_version=baseline_scope,
            followup_transcript=samples["meeting_02_followup_scope_change"],
            version_number=2,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

        reqs1 = r1["analysis"].requirements
        reqs3 = r3["analysis"].requirements
        diff = r2["diff"]

        # 20 structured assertions evaluated as 20 Task 3 evaluation cases
        checks = [
            len(reqs1) >= 4,
            all(bool(r.transcript_source) for r in reqs1),
            all(r.origin in {"client_explicit", "ai_assumption"} for r in reqs1),
            len(r1["analysis"].open_questions) >= 1,
            len(r1["scope"].acceptance_criteria) >= 4,
            len(r1["tasks"]) >= 6,
            all(t.low_hours <= t.likely_hours <= t.high_hours for t in r1["tasks"]),
            r1["proposal"].approval_status == "pending_human_approval",
            r3["proposal"].approval_status == "pending_human_approval",
            len(r3["analysis"].constraints) >= 1,
            len(r3["analysis"].missing_details) >= 1,
            len(diff.added_requirements) >= 1,
            len(diff.modified_requirements) >= 1,
            len(diff.removed_requirements) >= 1,
            len(diff.out_of_scope_requests) >= 1,
            len(diff.changed_delivery_expectations) == 1,
            r2["proposal"].approval_status == "pending_human_approval",
            (any(r.feasibility_classification == "existing_configuration" for r in reqs1) if cfg["kb_available"] else all(r.feasibility_classification == "needs_clarification" for r in reqs1)),
            (any(r.escalation_id is not None for r in reqs3) if cfg["kb_available"] else all(r.estimate_status == "pending_clarification" for r in reqs1)),
            len(r1["scope"].exclusions) >= 2,
        ]
        passed = sum(1 for c in checks if c)
        summary[cfg["name"]] = {
            "cases": len(checks),
            "passed": passed,
            "pass_rate": round(passed / len(checks), 4),
            "native_features_detected": sum(1 for r in reqs1 if r.feasibility_classification == "existing_configuration"),
            "likely_hours_baseline": r1["effort"].total_likely_hours,
            "likely_hours_followup": r2["effort"].total_likely_hours,
            "latency_ms": elapsed_ms,
        }

    out_path = Path(__file__).resolve().parent / "results.json"
    out_path.write_text(json.dumps({"summary": summary}, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    run_evaluation()
