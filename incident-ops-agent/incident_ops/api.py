"""Local, single-user demonstration API. No production infrastructure access."""
from pathlib import Path
from collections import deque
from threading import Lock
from time import monotonic
import os
from typing import Literal
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict
from starlette.middleware.trustedhost import TrustedHostMiddleware
from .engine import analyze
from .fixtures import list_scenarios, get_scenario
from .store import Store, DecisionConflict

WEB = Path(__file__).parent / "web"

class AnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str = Field(min_length=1, max_length=70)

class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]

class AnalysisBudget:
    """Process-local rolling-window budget; default eight investigations/minute."""
    def __init__(self, limit):
        self.limit = max(1, limit)
        self.timestamps = deque()
        self.lock = Lock()
    def allow(self):
        with self.lock:
            now = monotonic()
            while self.timestamps and now - self.timestamps[0] >= 60:
                self.timestamps.popleft()
            if len(self.timestamps) >= self.limit:
                return False
            self.timestamps.append(now)
            return True

def create_app(path=None, planner=None, analysis_limit=8):
    store = Store(path or os.environ.get("INCIDENT_OPS_DB", "state/runs.db"))
    if planner is None and os.environ.get("INCIDENT_OPS_MODEL") and os.environ.get("OPENAI_API_KEY"):
        from .planner import OpenAIPlanner
        planner = OpenAIPlanner(os.environ["OPENAI_API_KEY"], os.environ["INCIDENT_OPS_MODEL"])
    app = FastAPI(title="Incident Ops", version="1.0.0", docs_url=None, redoc_url=None)
    budget = AnalysisBudget(analysis_limit)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])

    @app.middleware("http")
    async def safety_headers(request: Request, call_next):
        origin = request.headers.get("origin")
        if request.method in {"POST", "PUT", "PATCH", "DELETE"} and origin and origin != str(request.base_url).rstrip("/"):
            return JSONResponse({"detail": "Cross-origin mutation refused"}, status_code=403)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/health")
    def health():
        return {"status": "ok", "mode": "model-assisted" if planner else "deterministic", "simulation_only": True}

    @app.get("/api/scenarios")
    def scenarios():
        return list_scenarios()

    @app.post("/api/analyze", status_code=201)
    def triage(body: AnalysisRequest):
        try:
            scenario = get_scenario(body.case_id)
        except KeyError:
            raise HTTPException(404, "Unknown scenario")
        if not budget.allow():
            raise HTTPException(429, "Local investigation budget reached; wait one minute")
        return store.create(analyze(scenario, planner))

    @app.get("/api/runs")
    def recent():
        return store.recent()

    @app.get("/api/runs/{ident}")
    def get_run(ident: str):
        try:
            return store.get(ident)
        except KeyError:
            raise HTTPException(404, "Run not found")

    @app.post("/api/runs/{ident}/decision")
    def decide(ident: str, body: DecisionRequest):
        try:
            return store.decide(ident, body.decision)
        except KeyError:
            raise HTTPException(404, "Run not found")
        except DecisionConflict as exc:
            raise HTTPException(409, str(exc))

    app.mount("/assets", StaticFiles(directory=WEB), name="assets")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(WEB / "index.html")

    return app
