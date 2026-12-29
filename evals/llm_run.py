"""Run the LLM-written answer path on the sealed test set with a local model.

    python -m evals.llm_run                    # sealed set v2 -> results/llm_v2.json
    python -m evals.llm_run test_sealed llm    # round 1 -> results/llm.json

Measures what the quote-only runs cannot: whether model-written answers stay grounded,
how often the grounding check blocks them, and the token cost.
"""
import json

from app.agent import build_agent, tuned_settings
from app.local_llm import local_llm
from evals.harness import RESULTS, load_set, run_case, summarise

if __name__ == "__main__":
    import sys
    set_name = sys.argv[1] if len(sys.argv) > 1 else "test_sealed_v2"
    out_name = sys.argv[2] if len(sys.argv) > 2 else "llm_v2"
    llm = local_llm()
    agent = build_agent(llm, settings=tuned_settings("hybrid_rerank"))
    rows = []
    for case in load_set(set_name):
        before = llm.usage
        row = run_case(agent, case)
        row["tokens"] = llm.usage - before
        rows.append(row)
        print(f"{'ok  ' if not row['fail'] else 'FAIL'} {row['why']:42} {case['question'][:50]}")
    run = {"mode": "hybrid_rerank", "set": f"llm_{set_name}", "llm": llm.model, "summary": summarise(rows), "rows": rows}
    (RESULTS / f"{out_name}.json").write_text(json.dumps({"runs": [run]}, indent=1))
    s = run["summary"]
    print("pass", s["pass"], "grounded", s["groundedness"], "tokens", s["tokens"], "p50", s["latency_ms"])
