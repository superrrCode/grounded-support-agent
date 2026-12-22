"""HTTP API and a one-page chat."""
import logging
import time
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from .agent import build_agent
from .llm import groq_llm

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("api")
app = FastAPI(title="Grounded Support Agent")
llm = groq_llm()
agent = build_agent(llm)


class Ask(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    email: str = Field(default="", max_length=120)


@app.get("/health")
def health():
    return {"ok": True, "llm": llm is not None}


@app.post("/ask")
def ask(body: Ask):
    start = time.perf_counter()
    result = agent.invoke({"question": body.question, "email": body.email})
    ms = round((time.perf_counter() - start) * 1000, 1)
    # The question itself is not logged: it may contain personal details.
    log.info("escalated=%s reason=%s ms=%s", result["escalated"], result.get("reason"), ms)
    passages = result.get("passages", [])
    # Sources back an answer, so a handoff has none. "considered" shows what the search saw.
    sources = [] if result["escalated"] else [f"{p['source']}: {p['heading']}" for p in passages]
    considered = [{k: p[k] for k in ("heading", "coverage", "similarity")} for p in passages]
    return {"answer": result["answer"], "escalated": result["escalated"],
            "reason": result.get("reason"), "sources": sources, "considered": considered, "ms": ms}


PAGE = Path(__file__).with_name("static") / "index.html"


@app.get("/", response_class=HTMLResponse)
def page():
    return PAGE.read_text(encoding="utf-8")
