"""Run the LLM-written answer path on the sealed test set with a local model.

    python -m evals.llm_run          # writes results/llm.json

Measures what the quote-only runs cannot: whether model-written answers stay grounded,
how often the grounding check blocks them, and the token cost.
"""
import json

from app.agent import build_agent, tuned_settings
from app.local_llm import local_llm
from evals.harness import RESULTS, load_set, run_case, summarise

if __name__ == "__main__":
    llm = local_llm()
    agent = build_agent(llm, settings=tuned_settings("hybrid_rerank"))
    rows = []
    for case in load_set("test_sealed"):
        before = llm.usage
        row = run_case(agent, case)
        row["tokens"] = llm.usage - before
        rows.append(row)
        print(f"{'ok  ' if not row['fail'] else 'FAIL'} {row['why']:42} {case['question'][:50]}")
    run = {"mode": "hybrid_rerank", "set": "llm_test_sealed", "llm": llm.model, "summary": summarise(rows), "rows": rows}
    (RESULTS / "llm.json").write_text(json.dumps({"runs": [run]}, indent=1))
    s = run["summary"]
    print("pass", s["pass"], "grounded", s["groundedness"], "tokens", s["tokens"], "p50", s["latency_ms"])
