"""Scores the agent on a question set.  Run: python -m evals.run [--llm] [--set heldout]

Sets: cases (default), dev_paraphrases (used to pick thresholds), heldout
(written before any tuning; never used to pick anything)."""
import json
import sys
from pathlib import Path

from app.agent import build_agent
from app.llm import groq_llm

CASES = Path(__file__).with_name("cases.jsonl")


def evaluate(llm=None, path: Path = CASES) -> dict:
    agent = build_agent(llm)
    cases = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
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
    name = sys.argv[sys.argv.index("--set") + 1] if "--set" in sys.argv else "cases"
    print(json.dumps(evaluate(groq_llm() if "--llm" in sys.argv else None, CASES.with_name(f"{name}.jsonl")), indent=2))
