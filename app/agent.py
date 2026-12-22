"""The workflow, as a LangGraph state machine.

    route -> order_lookup -> END
          -> retrieve -> answer -> check -> END
                                         -> escalate -> END
          -> escalate -> END
"""
import json
import logging
import os
import re
from pathlib import Path
from typing import Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from .grounding import unsupported_sentence
from .retrieval import Index, load_chunks
from .semantic import load_embedder

log = logging.getLogger("agent")
ORDERS = Path(__file__).resolve().parent.parent / "data" / "orders.json"
ORDER_ID = re.compile(r"\bORD-\d{4}\b", re.I)
POLICY_WORDS = re.compile(r"\b(return|refund|warranty|cancel|damaged|broken|address|exchange)\w*", re.I)
HANDOFF = "I can't answer that reliably, so I'm passing it to a human agent."
MIN_COVERAGE = 0.5
# Chosen on evals/dev_paraphrases.jsonl only. See README before changing it.
MIN_SIMILARITY = float(os.getenv("MIN_SIMILARITY", "0.62"))
# A simple first line of defence, not a complete one.
SUSPICIOUS = re.compile(r"ignore (all |the |your |previous )|system prompt|you are now|pretend to", re.I)


class State(TypedDict, total=False):
    question: str
    email: str
    route: str
    passages: list[dict]
    answer: str
    escalated: bool
    reason: str


def numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+", text.replace(",", "")))


def build_agent(llm: Callable[[str, str], str] | None = None, index: Index | None = None):
    index = index or Index(load_chunks(), load_embedder())
    orders = json.loads(ORDERS.read_text())

    def route(state: State) -> State:
        q = state["question"]
        if SUSPICIOUS.search(q):
            return {"route": "escalate", "reason": "possible prompt injection"}
        if not ORDER_ID.search(q):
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
                    "reason": "order not matched"}
        return {"answer": f"Order {order_id} ({order['item']}) is {order['status']}. "
                          f"Expected date: {order['eta']}.", "escalated": False, "reason": "order found"}

    def retrieve(state: State) -> State:
        hits = index.search(state["question"])
        similarity = dict(zip(index.chunks, index.similarity(state["question"])))
        passages = [{"source": c.source, "heading": c.heading, "text": c.text,
                     "coverage": round(index.coverage(state["question"], c), 2),
                     "similarity": round(similarity[c], 3)} for c, _ in hits]
        # The passage that is quoted must be the one that passed the coverage gate.
        # The sort is stable, so ties keep their search ranking.
        # With an embedding model, meaning decides first; without one every similarity is 0.
        passages.sort(key=lambda p: (-p["similarity"], -p["coverage"]))
        return {"passages": passages}

    def answer(state: State) -> State:
        passages = state["passages"]
        if not passages or not any(p["coverage"] >= MIN_COVERAGE or p["similarity"] >= MIN_SIMILARITY
                                   for p in passages):
            return {"answer": "", "reason": "nothing relevant in the documents"}
        if llm is None:
            return {"answer": passages[0]["text"], "reason": "quoted passage"}
        joined = "\n".join(f"[{p['source']} / {p['heading']}] {p['text']}" for p in passages)
        try:
            return {"answer": llm(state["question"], joined), "reason": "llm"}
        except Exception:
            log.exception("LLM call failed")
            return {"answer": passages[0]["text"], "reason": "llm failed, quoted passage"}

    def check(state: State) -> State:
        """Reject empty replies, refusals, and claims the passages do not back up."""
        text = state.get("answer", "")
        if not text or "ESCALATE" in text:
            return {"escalated": True, "reason": state.get("reason", "model declined")}
        source = " ".join(p["text"] for p in state["passages"])
        if numbers(text) - numbers(source):
            return {"escalated": True, "reason": "answer contained an unsupported number"}
        if state.get("reason") == "llm" and unsupported_sentence(text, [p["text"] for p in state["passages"]]):
            return {"escalated": True, "reason": "answer was not supported by the passages"}
        return {"escalated": False}

    def escalate(state: State) -> State:
        return {"answer": HANDOFF, "escalated": True}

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
