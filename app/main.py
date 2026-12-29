"""HTTP API and a one-page chat."""
import json
import logging
import os
import time
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from .agent import build_agent, tuned_settings
from .llm import groq_llm

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("api")
app = FastAPI(title="Grounded Support Agent")
llm = groq_llm()
MODE = os.getenv("RETRIEVAL_MODE", "keyword")  # keyword needs no model download; see README for the trade-off
agent = build_agent(llm, settings=tuned_settings(MODE))


class Ask(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    email: str = Field(default="", max_length=120)


@app.get("/health")
def health():
    return {"ok": True, "llm": llm is not None, "mode": MODE}


@app.post("/ask")
def ask(body: Ask):
    start = time.perf_counter()
    result = agent.invoke({"question": body.question, "email": body.email})
    ms = round((time.perf_counter() - start) * 1000, 1)
    # One JSON line per request. The question is not logged: it may contain personal details.
    log.info(json.dumps({"event": "ask", "mode": MODE, "escalated": result["escalated"],
                         "reason": result.get("reason"), "confidence": result.get("confidence"), "ms": ms}))
    passages = result.get("passages", [])
    # Sources back an answer, so a handoff has none. "considered" shows what the search saw.
    sources = [] if result["escalated"] else [f"{p['source']}: {p['heading']}" for p in passages]
    considered = [{k: p[k] for k in ("heading", "coverage", "similarity", "rerank") if k in p} for p in passages]
    return {"answer": result["answer"], "escalated": result["escalated"], "reason": result.get("reason"),
            "confidence": result.get("confidence"), "citations": result.get("citations", []),
            "sources": sources, "considered": considered, "ms": ms}


PAGE = Path(__file__).with_name("static") / "index.html"


@app.get("/", response_class=HTMLResponse)
def page():
    return PAGE.read_text(encoding="utf-8")
