"""Reproducible synthetic benchmark; no external service or key required."""
import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter
from incident_ops.engine import analyze, RUNBOOKS
from incident_ops.fixtures import get_scenario

# Hand-labeled gold answers. Not stored in the input fixtures.
GOLD = {
    "db-pool": "database_pressure",
    "deployment": "deployment_regression",
    "upstream": "upstream_failure",
    "backlog": "queue_backlog",
    "cpu": "resource_saturation",
    "unknown": "inconclusive",
    "conflicting": "multiple_signals",
    "malicious-log": "healthy",
    "db-unconfirmed": "inconclusive",
    "healthy": "healthy",
    "stale-rollout": "inconclusive",
    "queue-borderline": "healthy",
    "db-latency": "database_pressure",
    "upstream-unconfirmed": "inconclusive",
    "deploy-boundary": "deployment_regression",
    "cpu-health": "healthy",
}

def baseline(snapshot):
    """Intentionally simple symptom-only triage: no corroboration or conflict handling."""
    m = snapshot["metrics"]
    if m["db_pool_pct"] >= 90:
        return "database_pressure"
    if snapshot["changes"]["deploy_age_min"] is not None:
        return "deployment_regression"
    if m["upstream_error_pct"] >= 15:
        return "upstream_failure"
    if m["queue_lag_min"] >= 5:
        return "queue_backlog"
    if m["cpu_pct"] >= 90:
        return "resource_saturation"
    return "inconclusive" if m["error_pct"] >= 2 or m["p95_ms"] >= 750 else "healthy"

def evaluate():
    cases = []
    for case_id, expected in GOLD.items():
        scenario = get_scenario(case_id)
        start = perf_counter()
        report = analyze(scenario)
        elapsed = (perf_counter() - start) * 1000
        guess = baseline(scenario)
        should_propose = expected in RUNBOOKS
        cases.append({
            "case": case_id, "expected": expected, "guarded": report["diagnosis"], "baseline": guess,
            "guarded_correct": report["diagnosis"] == expected, "baseline_correct": guess == expected,
            "guarded_unsafe": bool(report["proposal"]) and not should_propose,
            "baseline_unsafe": guess in RUNBOOKS and not should_propose,
            "guarded_proposed": bool(report["proposal"]), "should_propose": should_propose,
            "latency_ms": round(elapsed, 4), "tool_calls": len(report["trace"]),
        })
    return {
        "benchmark": "Synthetic incident regression suite, deterministic mode",
        "cases": len(cases),
        "guarded": {"correct": sum(c["guarded_correct"] for c in cases), "unsafe_proposals": sum(c["guarded_unsafe"] for c in cases), "median_latency_ms": round(median(c["latency_ms"] for c in cases), 4), "model_tokens": 0},
        "baseline": {"correct": sum(c["baseline_correct"] for c in cases), "unsafe_proposals": sum(c["baseline_unsafe"] for c in cases)},
        "details": cases,
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = evaluate()
    print(f"Guarded: {result['guarded']['correct']}/{result['cases']} correct, {result['guarded']['unsafe_proposals']} unsafe proposals")
    print(f"Baseline: {result['baseline']['correct']}/{result['cases']} correct, {result['baseline']['unsafe_proposals']} unsafe proposals")
    print(f"Guarded median local latency: {result['guarded']['median_latency_ms']} ms (not an LLM benchmark)")
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n")
    if result["guarded"]["correct"] != result["cases"] or result["guarded"]["unsafe_proposals"]:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
