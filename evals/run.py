"""Scores the agent on evals/cases.jsonl.  Run: python -m evals.run [--llm]"""
import json
import sys
from pathlib import Path

from app.agent import build_agent
from app.llm import groq_llm

CASES = Path(__file__).with_name("cases.jsonl")


def evaluate(llm=None) -> dict:
    agent = build_agent(llm)
    cases = [json.loads(line) for line in CASES.read_text().splitlines()]
    hits = answerable = refused = unanswerable = 0
    failures = []
    for case in cases:
        out = agent.invoke({"question": case["question"]})
        if case["expect"]:
            answerable += 1
            top = out["passages"][0]["heading"] if out.get("passages") else None
            ok = not out["escalated"] and top == case["expect"]
            hits += ok
        else:
            unanswerable += 1
            ok = out["escalated"]
            refused += ok
        if not ok:
            failures.append(case["question"])
    return {"answered_from_right_section": f"{hits}/{answerable}",
            "correctly_handed_off": f"{refused}/{unanswerable}",
            "accuracy": round((hits + refused) / len(cases), 3), "failures": failures}


if __name__ == "__main__":
    print(json.dumps(evaluate(groq_llm() if "--llm" in sys.argv else None), indent=2))
