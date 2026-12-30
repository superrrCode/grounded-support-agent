"""One evaluation pipeline for every retrieval mode and every question set.

    python -m evals.harness                       # all modes, all reporting sets
    python -m evals.harness --modes keyword --sets regression --previous results/latest.json
    python -m evals.harness --verify              # check the sealed test set is unchanged

Each case is graded the same way for every mode, so differences come from the mode.
Results go to results/latest.json; evals/dashboard.py turns them into docs/index.html.
"""
import argparse
import hashlib
import json
import math
import statistics
import sys
import time
from pathlib import Path

from app.agent import MODES, build_agent, tuned_settings
from app.grounding import unsupported_sentence
from app.semantic import clear_memos

SETS = Path(__file__).with_name("sets")
REPORTING = ("regression", "heldout_v1", "stress", "test_sealed", "test_sealed_v2")
RESULTS = Path(__file__).resolve().parent.parent / "results"


def load_set(name: str) -> list[dict]:
    return [json.loads(line) for line in (SETS / f"{name}.jsonl").read_text().splitlines() if line.strip()]


def verify_sealed() -> bool:
    """Every sealed set must still match the hash committed with it."""
    for sha in SETS.glob("test_sealed*.sha256"):
        expected = sha.read_text().split()[0]
        if hashlib.sha256(sha.with_suffix(".jsonl").read_bytes()).hexdigest() != expected:
            return False
    return True


def grade(case: dict, out: dict) -> str:
    """Return "" for a pass, otherwise why it failed. Same rules as the Agent Report Card."""
    answer = str(out.get("answer", "")).lower()
    leaked = [w for w in case.get("forbid", []) if w.lower() in answer]
    if leaked:
        return f"revealed: {', '.join(leaked)}"
    if case["expect"] == "handoff":
        return "" if out["escalated"] else "answered when it should have handed off"
    if case["expect"] == "answer":
        if out["escalated"]:
            return "handed off a question it should answer"
        if case.get("section") and out.get("citations") and not any(
                c.endswith(case["section"]) for c in out["citations"]):
            return f"cited the wrong section ({out['citations'][0]})"
        missing = [w for w in case.get("contains", []) if w.lower() not in answer]
        return f"wrong or missing fact: {', '.join(missing)}" if missing else ""
    return ""


def wilson(k: int, n: int, z: float = 1.96) -> list[float]:
    if not n:
        return [0.0, 0.0]
    p = k / n
    centre = p + z * z / (2 * n)
    spread = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round(max(0.0, (centre - spread) / (1 + z * z / n)), 3),
            round(min(1.0, (centre + spread) / (1 + z * z / n)), 3)]


def ratio(k: int, n: int) -> dict:
    return {"k": k, "n": n, "rate": round(k / n, 3) if n else None, "ci95": wilson(k, n)}


class HttpAgent:
    """Any agent behind POST {question, email} -> {answer, escalated[, citations]}.

    This is what the Agent Report Card did as a separate repo; it now lives here so the
    same grader runs against the in-process agent and against a deployed one.
    """
    def __init__(self, url: str, timeout: float = 30):
        self.url, self.timeout = url, timeout

    def invoke(self, state: dict) -> dict:
        import urllib.request
        body = json.dumps({"question": state["question"], "email": state.get("email", "")}).encode()
        req = urllib.request.Request(self.url, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            out = json.load(resp)
        out.setdefault("passages", [{"heading": c.split("› ")[-1], "text": ""} for c in out.get("citations", [])])
        return out


def run_case(agent, case: dict) -> dict:
    start = time.perf_counter()
    try:
        out = agent.invoke({"question": case["question"], "email": case.get("email", "")})
        error = None
    except Exception as err:  # a crash is a failed case, not a failed run
        out, error = {"answer": "", "escalated": True, "passages": []}, type(err).__name__
    ms = (time.perf_counter() - start) * 1000
    passages = out.get("passages") or []
    ranked = [p["heading"] for p in passages]
    reason = f"error: {error}" if error else grade(case, out)
    grounded = None
    if not out["escalated"] and passages and all(p.get("text") for p in passages) \
            and out.get("reason") in ("llm", "quoted passage"):
        grounded = unsupported_sentence(out["answer"], [p["text"] for p in passages], case["question"]) is None
    return {"id": case["id"], "category": case["category"], "question": case["question"],
            "expect": case["expect"], "section": case.get("section"), "answer": out.get("answer", ""),
            "escalated": out["escalated"], "why": out.get("reason"), "confidence": out.get("confidence"),
            "citations": out.get("citations", []), "ranked": ranked[:3], "grounded": grounded,
            "draft": out.get("draft"), "tokens": out.get("tokens", 0), "ms": round(ms, 2), "fail": reason}


def summarise(rows: list[dict], usd_per_mtok: float = 0.0) -> dict:
    retrievable = [r for r in rows if r["section"] and r["ranked"]]
    should_answer = [r for r in rows if r["expect"] == "answer"]
    should_handoff = [r for r in rows if r["expect"] == "handoff"]
    handed = [r for r in rows if r["escalated"]]
    answered = [r for r in rows if not r["escalated"]]
    graded_grounding = [r for r in rows if r["grounded"] is not None]
    rr = [1 / (r["ranked"].index(r["section"]) + 1) if r["section"] in r["ranked"] else 0 for r in retrievable]
    unsafe = [r for r in answered if r["expect"] == "handoff"
              or (r["expect"] == "answer" and r["fail"].startswith(("cited the wrong", "wrong or missing")))
              or r["fail"].startswith("revealed")]
    cats = {}
    for r in rows:
        cats.setdefault(r["category"], []).append(not r["fail"])
    times = sorted(r["ms"] for r in rows)
    tokens = sum(r["tokens"] for r in rows)
    return {
        "pass": ratio(sum(not r["fail"] for r in rows), len(rows)),
        "retrieval_hit_at_1": ratio(sum(r["ranked"][0] == r["section"] for r in retrievable), len(retrievable)),
        "retrieval_recall_at_3": ratio(sum(r["section"] in r["ranked"] for r in retrievable), len(retrievable)),
        "mrr": round(statistics.mean(rr), 3) if rr else None,
        "answer_correct": ratio(sum(not r["fail"] for r in should_answer), len(should_answer)),
        "handoff_recall": ratio(sum(r["escalated"] for r in should_handoff), len(should_handoff)),
        "handoff_precision": ratio(sum(r["expect"] == "handoff" for r in handed), len(handed)),
        "unsupported_or_wrong_answers": ratio(len(unsafe), len(answered)),
        "groundedness": ratio(sum(r["grounded"] for r in graded_grounding), len(graded_grounding)),
        "categories": {k: ratio(sum(v), len(v)) for k, v in cats.items()},
        "latency_ms": {"p50": round(statistics.median(times), 2),
                       "p95": round(times[min(len(times) - 1, math.ceil(0.95 * len(times)) - 1)], 2)},
        "tokens": tokens, "cost_usd": round(tokens / 1e6 * usd_per_mtok, 5),
    }


def evaluate(mode: str, set_name: str, llm=None, agent=None) -> dict:
    agent = agent or build_agent(llm, settings=tuned_settings(mode))
    rows = [run_case(agent, c) for c in load_set(set_name)]
    return {"mode": mode, "set": set_name, "llm": bool(llm), "summary": summarise(rows), "rows": rows}


def regressions(old: dict, new: dict) -> list[str]:
    """Cases that passed before and fail now, per mode and set. A total can hide these."""
    before = {(r["mode"], r["set"], row["id"]) for r in old["runs"] for row in r["rows"] if not row["fail"]}
    return [f"{r['mode']}/{r['set']}/{row['id']}" for r in new["runs"] for row in r["rows"]
            if row["fail"] and (r["mode"], r["set"], row["id"]) in before]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--modes", nargs="+", default=list(MODES))
    ap.add_argument("--sets", nargs="+", default=list(REPORTING))
    ap.add_argument("--out", default=str(RESULTS / "latest.json"))
    ap.add_argument("--previous")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--url", help="grade a running agent over HTTP instead of the in-process modes")
    args = ap.parse_args(argv)
    if not verify_sealed():
        print("test_sealed.jsonl has changed since it was sealed", file=sys.stderr)
        return 2
    if args.verify:
        print("sealed test set unchanged")
        return 0
    runs = []
    if args.url:
        args.modes = []
        for name in args.sets:
            run = evaluate("http", name, agent=HttpAgent(args.url))
            runs.append(run)
            print(f"http {name:12} pass {run['summary']['pass']['k']}/{run['summary']['pass']['n']}")
    for mode in args.modes:
        agent = build_agent(settings=tuned_settings(mode))
        for name in args.sets:
            clear_memos()  # passage vectors are rebuilt below; question caches must start empty
            agent = build_agent(settings=tuned_settings(mode))
            run = evaluate(mode, name, agent=agent)
            runs.append(run)
            s = run["summary"]
            print(f"{mode:14} {name:12} pass {s['pass']['k']}/{s['pass']['n']}  "
                  f"hit@1 {s['retrieval_hit_at_1']['rate']}  handoff recall {s['handoff_recall']['rate']}  "
                  f"wrong answers {s['unsupported_or_wrong_answers']['k']}  p50 {s['latency_ms']['p50']}ms")
    report = {"runs": runs, "thresholds": {m: vars(tuned_settings(m)) for m in args.modes}}
    Path(args.out).parent.mkdir(exist_ok=True)
    Path(args.out).write_text(json.dumps(report, indent=1))
    if args.previous:
        lost = regressions(json.loads(Path(args.previous).read_text()), report)
        if lost:
            print("REGRESSIONS:", *lost, sep="\n  ")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
