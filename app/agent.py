"""The workflow, as a LangGraph state machine.

    route -> order_lookup -> END
          -> retrieve -> answer -> check -> END
                                         -> escalate -> END
          -> escalate -> END

Retrieval runs in one of four modes so they can be compared on the same questions
(see evals/harness.py). Each mode has its own confidence gate; the thresholds were
picked on evals/sets/dev.jsonl only (evals/tune.py).
"""
import json
import logging
import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from .grounding import unsupported_sentence
from .guard import injection_family
from .retrieval import Index, load_chunks
from .scope import topics, vague
from .semantic import load_embedder, load_reranker

log = logging.getLogger("agent")
ORDERS = Path(__file__).resolve().parent.parent / "data" / "orders.json"
ORDER_ID = re.compile(r"\bORD-\d{4}\b", re.I)
POLICY_WORDS = re.compile(r"\b(return|refund|warranty|cancel|damaged|broken|address|exchange)\w*", re.I)
HANDOFF = "I can't answer that reliably, so I'm passing it to a human agent."
MODES = ("keyword", "semantic", "hybrid", "hybrid_rerank")


@dataclass
class Settings:
    """Confidence thresholds. Defaults are the values chosen on the dev set (evals/tune.py)."""
    mode: str = "keyword"
    min_coverage: float = 0.5      # share of question words found in the passage (keyword gate)
    min_similarity: float = 0.62   # embedding cosine (semantic / hybrid gate)
    min_rerank: float = 0.0        # cross-encoder logit (hybrid_rerank gate)
    min_margin: float = 0.0        # top-1 minus top-2 rerank score from another section; below = ambiguous
    candidates: int = 5            # passages the reranker sees
    clarify: bool = True           # round 2: hand off vague and two-topic questions (app/scope.py)

    @classmethod
    def from_env(cls) -> "Settings":
        s = cls(mode=os.getenv("RETRIEVAL_MODE", "keyword"))
        for name in ("min_coverage", "min_similarity", "min_rerank", "min_margin"):
            if os.getenv(name.upper()):
                setattr(s, name, float(os.environ[name.upper()]))
        return s


TUNED = Path(__file__).with_name("thresholds.json")


def tuned_settings(mode: str) -> Settings:
    """Settings for a mode, with the thresholds evals/tune.py wrote (dev set only)."""
    s = Settings(mode=mode)
    if TUNED.exists():
        for k, v in json.loads(TUNED.read_text()).get(mode, {}).items():
            setattr(s, k, v)
    return s


class State(TypedDict, total=False):
    question: str
    email: str
    route: str
    passages: list[dict]
    answer: str
    escalated: bool
    reason: str
    confidence: float
    citations: list[str]
    draft: str  # what the model wrote, kept for audits even when it is not shown


def numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+", text.replace(",", "")))


def sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def build_agent(llm: Callable[[str, str], str] | None = None, index: Index | None = None,
                rerank=None, settings: Settings | None = None):
    settings = settings or Settings.from_env()
    if settings.mode not in MODES:
        raise ValueError(f"unknown mode {settings.mode!r}; use one of {MODES}")
    needs_models = settings.mode != "keyword"
    index = index or Index(load_chunks(), load_embedder(force=needs_models))
    if settings.mode == "hybrid_rerank":
        rerank = rerank or load_reranker(force=True)
    orders = json.loads(ORDERS.read_text())

    def route(state: State) -> State:
        q = state["question"]
        family = injection_family(q)
        if family:
            return {"route": "escalate", "reason": f"possible prompt injection ({family})"}
        if not ORDER_ID.search(q):
            if settings.clarify and vague(q):
                return {"route": "escalate", "reason": "too vague: no policy or product named"}
            if settings.clarify and len(topics(q, index)) > 1:
                return {"route": "escalate", "reason": "asks about more than one topic"}
            return {"route": "docs"}
        if POLICY_WORDS.search(q):
            # An order status is not an answer to "can I return it?".
            return {"route": "escalate", "reason": "policy question about a specific order"}
        return {"route": "order"}

    def order_lookup(state: State) -> State:
        order_id = ORDER_ID.search(state["question"]).group(0).upper()
        order = orders.get(order_id)
        # Same reply for "unknown" and "not yours", so order IDs can't be probed.
        if not order or order["email"] != state.get("email", "").strip().lower():
            return {"answer": "I couldn't find that order for this email address.", "escalated": False,
                    "reason": "order not matched", "confidence": 1.0}
        return {"answer": f"Order {order_id} ({order['item']}) is {order['status']}. "
                          f"Expected date: {order['eta']}.", "escalated": False, "reason": "order found",
                "confidence": 1.0}

    def retrieve(state: State) -> State:
        q = state["question"]
        k = settings.candidates if settings.mode == "hybrid_rerank" else 3
        hits = index.search(q, k=k, mode="hybrid" if settings.mode == "hybrid_rerank" else settings.mode)
        sims = dict(zip(index.chunks, index.similarity(q))) if index.embed else {}
        passages = [{"source": c.source, "heading": c.heading, "text": c.text,
                     "coverage": round(index.coverage(q, c), 3),
                     "similarity": round(sims.get(c, 0.0), 3)} for c, _ in hits]
        if settings.mode == "hybrid_rerank":
            for p in passages:
                p["rerank"] = round(rerank(q, f"{p['heading']}. {p['text']}"), 3)
            passages.sort(key=lambda p: -p["rerank"])
        elif settings.mode in ("semantic", "hybrid") and index.embed:
            passages.sort(key=lambda p: (-p["similarity"], -p["coverage"]))
        else:
            passages.sort(key=lambda p: -p["coverage"])  # stable: ties keep search order
        return {"passages": passages}

    def gate(q: str, passages: list[dict]) -> tuple[bool, float, str]:
        """Is the top passage good enough to answer from? Returns (ok, confidence, reason)."""
        top = passages[0]
        if settings.mode == "keyword":
            return top["coverage"] >= settings.min_coverage, top["coverage"], "too few question words in the passage"
        if settings.mode == "semantic":
            return top["similarity"] >= settings.min_similarity, top["similarity"], "nothing close in meaning"
        if settings.mode == "hybrid":
            ok = top["coverage"] >= settings.min_coverage or top["similarity"] >= settings.min_similarity
            return ok, max(top["coverage"], top["similarity"]), "weak keyword and meaning match"
        conf = sigmoid(top["rerank"])
        if top["rerank"] < settings.min_rerank:
            return False, conf, "the reranker says no passage answers it"
        rival = next((p for p in passages[1:] if p["heading"] != top["heading"]), None)
        if rival and top["rerank"] - rival["rerank"] < settings.min_margin:
            return False, conf, f"ambiguous between '{top['heading']}' and '{rival['heading']}'"
        return True, conf, ""

    def answer(state: State) -> State:
        passages = state["passages"]
        if not passages:
            return {"answer": "", "reason": "nothing relevant in the documents", "confidence": 0.0}
        ok, conf, why = gate(state["question"], passages)
        if not ok:
            return {"answer": "", "reason": why, "confidence": round(conf, 3)}
        top = passages[0]
        cite = f"{top['source']} › {top['heading']}"
        if llm is None:
            return {"answer": top["text"], "reason": "quoted passage", "confidence": round(conf, 3),
                    "citations": [cite]}
        used = passages[:2]
        joined = "\n".join(f"[{i + 1}] ({p['source']} / {p['heading']}) {p['text']}" for i, p in enumerate(used))
        try:
            text = llm(state["question"], joined)
        except Exception:
            log.exception("LLM call failed")
            return {"answer": top["text"], "reason": "llm failed, quoted passage",
                    "confidence": round(conf, 3), "citations": [cite]}
        cited = sorted({int(n) for n in re.findall(r"\[(\d)\]", text) if 0 < int(n) <= len(used)})
        citations = [f"{used[i - 1]['source']} › {used[i - 1]['heading']}" for i in cited] or [cite]
        clean = re.sub(r"\s*\[\d\]", "", text).strip()
        return {"answer": clean, "draft": clean, "reason": "llm",
                "confidence": round(conf, 3), "citations": citations}

    def check(state: State) -> State:
        """Reject empty replies, refusals, and claims the passages do not back up."""
        text = state.get("answer", "")
        if not text:
            return {"escalated": True, "reason": state.get("reason") or "no answer"}
        if "ESCALATE" in text:
            return {"escalated": True, "reason": "model declined"}
        source = " ".join(p["text"] for p in state["passages"])
        if numbers(text) - numbers(source) - numbers(state["question"]):
            return {"escalated": True, "reason": "answer contained an unsupported number"}
        if state.get("reason") == "llm" and unsupported_sentence(text, [p["text"] for p in state["passages"]], state["question"]):
            return {"escalated": True, "reason": "answer was not supported by the passages"}
        return {"escalated": False}

    def escalate(state: State) -> State:
        return {"answer": HANDOFF, "escalated": True, "citations": []}

    graph = StateGraph(State)
    for name, fn in [("route", route), ("order_lookup", order_lookup), ("retrieve", retrieve),
                     ("answer", answer), ("check", check), ("escalate", escalate)]:
        graph.add_node(name, fn)
    graph.add_edge(START, "route")
    graph.add_conditional_edges("route", lambda s: s["route"],
                                {"order": "order_lookup", "docs": "retrieve", "escalate": "escalate"})
    graph.add_edge("retrieve", "answer")
    graph.add_edge("answer", "check")
    graph.add_conditional_edges("check", lambda s: "escalate" if s["escalated"] else "done",
                                {"escalate": "escalate", "done": END})
    graph.add_edge("order_lookup", END)
    graph.add_edge("escalate", END)
    return graph.compile()
