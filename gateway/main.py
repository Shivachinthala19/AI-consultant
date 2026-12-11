from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware


ROOT_DIR = Path(__file__).resolve().parent.parent
PROCESSES: list[subprocess.Popen[Any]] = []

T1_PORT = os.environ.get("TASK1_INTERNAL_PORT", "8001")
T2_PORT = os.environ.get("TASK2_INTERNAL_PORT", "8002")
T3_PORT = os.environ.get("TASK3_INTERNAL_PORT", "8003")

TARGETS = {
    "task1": f"http://127.0.0.1:{T1_PORT}",
    "task2": f"http://127.0.0.1:{T2_PORT}",
    "task3": f"http://127.0.0.1:{T3_PORT}",
}


def start_backends() -> None:
    env_base = os.environ.copy()
    env_base["TASK1_BASE_URL"] = TARGETS["task1"]

    t1_env = env_base.copy()
    t1_cmd = [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", T1_PORT]
    PROCESSES.append(subprocess.Popen(t1_cmd, cwd=str(ROOT_DIR / "task1-knowledge-brain"), env=t1_env))

    t2_env = env_base.copy()
    t2_env["PORT"] = T2_PORT
    dist_entry = ROOT_DIR / "task2-inbox-agent" / "dist" / "server.js"
    if dist_entry.exists():
        t2_cmd = ["node", str(dist_entry)]
    else:
        t2_cmd = ["node", "node_modules/tsx/dist/cli.mjs", "src/server.ts"]
    PROCESSES.append(subprocess.Popen(t2_cmd, cwd=str(ROOT_DIR / "task2-inbox-agent"), env=t2_env))

    t3_env = env_base.copy()
    t3_cmd = [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", T3_PORT]
    PROCESSES.append(subprocess.Popen(t3_cmd, cwd=str(ROOT_DIR / "task3-meeting-to-scope"), env=t3_env))

    # Wait briefly for internal backends to bind ports
    deadline = time.time() + 20.0
    while time.time() < deadline:
        ok = True
        for url in TARGETS.values():
            try:
                r = httpx.get(f"{url}/health", timeout=1.0)
                if r.status_code != 200:
                    ok = False
                    break
            except Exception:
                ok = False
                break
        if ok:
            break
        time.sleep(0.5)


def stop_backends() -> None:
    for proc in PROCESSES:
        if proc.poll() is None:
            proc.terminate()
    for proc in PROCESSES:
        if proc.poll() is None:
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
    PROCESSES.clear()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    start_backends()
    try:
        yield
    finally:
        stop_backends()


app = FastAPI(
    title="AI Tech Consultant — Unified Single-Backend HTTP Gateway",
    description="Routes /task1, /task2, and /task3 to the 3 isolated internal services while preserving HTTP boundaries.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def gateway_root() -> dict[str, Any]:
    return {
        "service": "AI Tech Consultant — Unified Backend Gateway",
        "status": "running",
        "endpoints": {
            "gateway_health": "/health",
            "task1_knowledge_brain": "/task1/health (docs: /task1/docs)",
            "task2_inbox_agent": "/task2/health",
            "task3_meeting_to_scope": "/task3/health (docs: /task3/docs)",
        },
    }


@app.get("/health")
async def gateway_health() -> dict[str, Any]:
    statuses: dict[str, Any] = {}
    async with httpx.AsyncClient(timeout=3.0) as client:
        for name, base in TARGETS.items():
            try:
                r = await client.get(f"{base}/health")
                statuses[name] = r.json() if r.status_code == 200 else {"status": f"http_{r.status_code}"}
            except Exception as exc:
                statuses[name] = {"status": "unreachable", "error": str(exc)}
    all_ok = all(v.get("status") == "ok" for v in statuses.values())
    return {"status": "ok" if all_ok else "degraded", "services": statuses}


@app.api_route("/{service}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
async def proxy_service_root(service: str, request: Request) -> Response:
    return await proxy_service(service, "", request)


@app.api_route("/{service}/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
async def proxy_service(service: str, path: str, request: Request) -> Response:
    base = TARGETS.get(service)
    if base is None:
        return Response(content='{"detail":"Unknown service prefix. Use /task1, /task2, or /task3."}', status_code=404, media_type="application/json")

    target_url = f"{base}/{path}"
    if request.url.query:
        target_url = f"{target_url}?{request.url.query}"

    body = await request.body()
    headers = {
        k: v
        for k, v in request.headers.items()
        if k.lower() not in {"host", "content-length", "connection"}
    }

    async with httpx.AsyncClient(timeout=120.0) as client:
        upstream = await client.request(
            method=request.method,
            url=target_url,
            content=body if body else None,
            headers=headers,
        )

    excluded = {"content-encoding", "transfer-encoding", "connection"}
    resp_headers = {k: v for k, v in upstream.headers.items() if k.lower() not in excluded}
    return Response(content=upstream.content, status_code=upstream.status_code, headers=resp_headers)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    uvicorn.run(app, host="0.0.0.0", port=port)
