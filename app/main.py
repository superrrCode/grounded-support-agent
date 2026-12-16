"""HTTP API and a one-page chat."""
import logging
import time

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
    sources = [f"{p['source']}: {p['heading']}" for p in result.get("passages", [])]
    return {"answer": result["answer"], "escalated": result["escalated"],
            "reason": result.get("reason"), "sources": sources, "ms": ms}


PAGE = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Support agent</title><style>body{font:16px system-ui;max-width:640px;margin:40px auto;padding:0 16px}
input{width:100%;padding:10px;margin:6px 0;box-sizing:border-box}button{padding:10px 18px}pre{white-space:pre-wrap}</style>
<h1>Support agent</h1><form id="f"><input id="q" placeholder="Ask about returns, shipping or an order" required>
<input id="e" placeholder="Email (only for order questions)"><button>Ask</button></form><pre id="out"></pre>
<script>f.onsubmit=async ev=>{ev.preventDefault();out.textContent='Thinking...';
const r=await fetch('/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q.value,email:e.value})});
const d=await r.json();out.textContent=r.ok?d.answer+(d.sources.length?'\\n\\nSources:\\n'+d.sources.join('\\n'):''):'Please enter a shorter question.'}</script>"""


@app.get("/", response_class=HTMLResponse)
def page():
    return PAGE
