from __future__ import annotations

import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

TASK3_ROOT = Path(__file__).resolve().parents[1]
if str(TASK3_ROOT) not in sys.path:
    sys.path.insert(0, str(TASK3_ROOT))

from agents.orchestrator import MeetingToScopeOrchestrator
from app.db import Task3Store
from app.knowledge_client import KnowledgeBrainHttpClient
from transcripts.loader import load_sample_transcripts, split_transcript_into_sections


def _mock_kb_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        if request.url.path == "/query":
            body = request.read().decode("utf-8").lower()
            if any(k in body for k in ["stripe", "domain", "csv", "recaptcha", "events", "badge", "maps"]):
                return httpx.Response(
                    200,
                    json={
                        "query_id": "qry_test",
                        "answer": "Native Brilliant Directories feature documented in Admin Settings.",
                        "status": "answered",
                        "sources": [
                            {
                                "article_id": "art_1",
                                "title": "Brilliant Directories Native Setup",
                                "url": "https://support.brilliantdirectories.com/support/solutions/articles/1001",
                                "section": "Setup",
                                "score": 0.85,
                                "snippet": "Configure in Admin Dashboard.",
                            }
                        ],
                        "confidence": 0.82,
                        "needs_human": False,
                        "escalation_id": None,
                        "image_references": [],
                    },
                )
            return httpx.Response(
                200,
                json={
                    "query_id": "qry_miss",
                    "answer": "Insufficient verified documentation.",
                    "status": "insufficient_evidence",
                    "sources": [],
                    "confidence": None,
                    "needs_human": True,
                    "escalation_id": "esc_kb_1",
                    "image_references": [],
                },
            )
        if request.url.path == "/escalations":
            return httpx.Response(200, json={"escalation_id": "esc_kb_manual"})
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def test_sample_transcripts_exist_and_staged_splitter_preserves_timestamps():
    samples = load_sample_transcripts()
    assert len(samples) >= 3
    assert "meeting_01_discovery" in samples
    assert "meeting_02_followup_scope_change" in samples
    assert "meeting_03_portal_onboarding" in samples

    sections = split_transcript_into_sections(samples["meeting_01_discovery"], max_lines_per_section=4)
    assert len(sections) >= 2
    assert sections[0].start_timestamp == "00:00:15"
    assert "Client (Jordan)" in sections[0].speaker_list


def test_task3_full_pipeline_requires_human_baseline_before_followup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import app.main as main_mod

    test_store = Task3Store(str(tmp_path / "t3.json"))
    test_kb = KnowledgeBrainHttpClient("http://mock-kb", transport=_mock_kb_transport())
    test_orch = MeetingToScopeOrchestrator(test_kb)

    monkeypatch.setattr(main_mod, "store", test_store)
    monkeypatch.setattr(main_mod, "kb_client", test_kb)
    monkeypatch.setattr(main_mod, "orchestrator", test_orch)

    client = TestClient(main_mod.app)
    samples = load_sample_transcripts()

    # 1. Analyze Discovery meeting
    res1 = client.post(
        "/transcripts/analyze",
        json={
            "project_name": "Acme Chamber Directory",
            "client_name": "Acme Chamber",
            "meeting_title": "Discovery Call",
            "transcript": samples["meeting_01_discovery"],
            "hourly_rate_usd": 150,
        },
    )
    assert res1.status_code == 200
    body1 = res1.json()
    project_id = body1["project"]["project_id"]
    proposal_id = body1["proposal"]["proposal_id"]
    assert body1["proposal"]["approval_status"] == "pending_human_approval"

    reqs = body1["scope_version"]["requirements"]
    assert any(r["feasibility_classification"] == "existing_configuration" for r in reqs)
    assert any(r["feasibility_classification"] == "existing_feature_with_limitations" for r in reqs)

    # 2. Follow-up BEFORE human approval MUST be blocked (409)
    blocked = client.post(
        f"/projects/{project_id}/followup",
        json={"meeting_title": "Follow-up", "transcript": samples["meeting_02_followup_scope_change"]},
    )
    assert blocked.status_code == 409

    # 3. Human approves baseline proposal
    app_res = client.post(
        f"/proposals/{proposal_id}/approve",
        json={"action": "approve", "reviewer_name": "Maya Consultant", "notes": "Baseline approved"},
    )
    assert app_res.status_code == 200
    assert app_res.json()["proposal"]["approval_status"] == "approved"

    # 4. Follow-up comparison against human-approved baseline
    res2 = client.post(
        f"/projects/{project_id}/followup",
        json={"meeting_title": "Follow-up Alignment", "transcript": samples["meeting_02_followup_scope_change"]},
    )
    assert res2.status_code == 200
    diff = res2.json()["diff"]
    assert len(diff["added_requirements"]) >= 1
    assert len(diff["modified_requirements"]) >= 1
    assert len(diff["removed_requirements"]) >= 1
    assert len(diff["out_of_scope_requests"]) >= 1
    assert len(diff["changed_delivery_expectations"]) == 1
    assert res2.json()["proposal"]["approval_status"] == "pending_human_approval"
