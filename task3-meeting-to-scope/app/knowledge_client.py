from __future__ import annotations

from typing import Any
import httpx

from app.config import settings


class KnowledgeBrainHttpClient:
    """Typed HTTP client calling Task 1 Knowledge Brain endpoints (never duplicates Task 1 logic)."""

    def __init__(
        self,
        base_url: str | None = None,
        timeout_seconds: float = 8.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = (base_url or settings.task1_base_url).rstrip("/")
        self.timeout = timeout_seconds
        self.transport = transport

    def _client(self) -> httpx.Client:
        kwargs: dict[str, Any] = {"timeout": self.timeout}
        if self.transport is not None:
            kwargs["transport"] = self.transport
        return httpx.Client(**kwargs)

    def check_health(self) -> bool:
        try:
            with httpx.Client(timeout=1.5, transport=self.transport) as client:
                r = client.get(f"{self.base_url}/health")
                return r.status_code == 200
        except Exception:
            return False

    def query_feature(self, question: str, req_code: str) -> dict[str, Any]:
        try:
            with self._client() as client:
                resp = client.post(
                    f"{self.base_url}/query",
                    json={
                        "question": question,
                        "top_k": 4,
                        "caller_service": "task3-meeting-to-scope",
                        "caller_context": {"req_code": req_code},
                    },
                )
                resp.raise_for_status()
                return {"available": True, "data": resp.json()}
        except Exception as exc:
            return {"available": False, "error": str(exc)}

    def create_escalation(self, question: str, reason: str, req_code: str) -> str | None:
        try:
            with self._client() as client:
                resp = client.post(
                    f"{self.base_url}/escalations",
                    json={
                        "question": question,
                        "reason": reason,
                        "caller_service": "task3-meeting-to-scope",
                        "context": {"req_code": req_code},
                    },
                )
                resp.raise_for_status()
                return resp.json().get("escalation_id")
        except Exception:
            return None
