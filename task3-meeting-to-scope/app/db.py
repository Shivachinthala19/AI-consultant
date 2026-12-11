from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app.config import settings


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Task3Store:
    """Persists projects, meetings, scope versions, human-approved baselines, and proposals."""

    def __init__(self, data_path: str | None = None) -> None:
        self.path = Path(data_path or settings.data_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.projects: dict[str, dict[str, Any]] = {}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self.save()
            return
        try:
            self.projects = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            self.projects = {}

    def save(self) -> None:
        self.path.write_text(json.dumps(self.projects, indent=2), encoding="utf-8")

    def get_or_create_project(self, project_id: Optional[str], name: str, client_name: str) -> dict[str, Any]:
        if project_id and project_id in self.projects:
            return self.projects[project_id]
        pid = project_id or f"prj_{uuid.uuid4().hex[:10]}"
        proj = {
            "project_id": pid,
            "name": name,
            "client_name": client_name,
            "approved_baseline_scope_id": None,
            "created_at": utc_now(),
            "meetings": [],
            "scope_versions": [],
            "proposals": [],
        }
        self.projects[pid] = proj
        self.save()
        return proj

    def save_run(
        self,
        *,
        project_id: str,
        meeting_title: str,
        is_followup: bool,
        raw_transcript: str,
        pipeline_result: dict[str, Any],
    ) -> dict[str, Any]:
        proj = self.projects[project_id]
        meeting_id = f"mtg_{uuid.uuid4().hex[:10]}"
        analysis = pipeline_result["analysis"]

        proj["meetings"].append(
            {
                "meeting_id": meeting_id,
                "title": meeting_title,
                "is_followup": is_followup,
                "raw_transcript": raw_transcript,
                "sections": [s.model_dump() for s in analysis.sections],
                "decisions": analysis.decisions,
                "constraints": analysis.constraints,
                "contradictions": analysis.contradictions,
                "missing_details": analysis.missing_details,
                "open_questions": analysis.open_questions,
                "delivery_expectations": analysis.delivery_expectations,
                "created_at": utc_now(),
            }
        )

        scope_entry = {
            "scope_version_id": pipeline_result["scope_version_id"],
            "meeting_id": meeting_id,
            "version_number": pipeline_result["version_number"],
            "is_baseline": False,
            "is_human_approved": False,
            "delivery_expectations": analysis.delivery_expectations,
            "requirements": [r.model_dump() for r in analysis.requirements],
            "scope": pipeline_result["scope"].model_dump(),
            "tasks": [t.model_dump() for t in pipeline_result["tasks"]],
            "effort": pipeline_result["effort"].model_dump(),
            "diff": pipeline_result["diff"].model_dump() if "diff" in pipeline_result else None,
            "created_at": utc_now(),
        }
        proj["scope_versions"].append(scope_entry)
        proj["proposals"].append(pipeline_result["proposal"].model_dump())
        self.save()
        return {"meeting_id": meeting_id, "scope_version": scope_entry, "proposal": proj["proposals"][-1]}

    def approve_proposal(self, proposal_id: str, action: str, reviewer_name: str, notes: str) -> dict[str, Any]:
        for proj in self.projects.values():
            for prop in proj["proposals"]:
                if prop["proposal_id"] == proposal_id:
                    prop["approval_status"] = "approved" if action == "approve" else "rejected"
                    prop["approved_by"] = reviewer_name
                    prop["approval_notes"] = notes
                    prop["approved_at"] = utc_now()

                    if action == "approve":
                        scv_id = prop["scope_version_id"]
                        for scv in proj["scope_versions"]:
                            if scv["scope_version_id"] == scv_id:
                                scv["is_human_approved"] = True
                                scv["is_baseline"] = True
                                proj["approved_baseline_scope_id"] = scv_id
                    self.save()
                    return {"project": proj, "proposal": prop}
        raise KeyError(f"Proposal {proposal_id} not found.")

    def get_approved_baseline(self, project_id: str) -> Optional[dict[str, Any]]:
        proj = self.projects.get(project_id)
        if not proj:
            raise KeyError(f"Project {project_id} not found.")
        base_id = proj.get("approved_baseline_scope_id")
        if not base_id:
            return None
        for scv in proj["scope_versions"]:
            if scv["scope_version_id"] == base_id and scv.get("is_human_approved"):
                return scv
        return None
