"""Bounded tool-driven triage. The policy, not a model, authorizes proposals."""
from copy import deepcopy
from time import perf_counter

TOOLS = ("metrics", "events", "changes", "runbooks")
RUNBOOKS = {
    "database_pressure": {"action": "scale_database_pool", "label": "Simulate increasing database pool capacity", "guidance": "Confirm pool exhaustion and inspect connection limits before scaling. Verify error rate afterwards."},
    "deployment_regression": {"action": "rollback_release", "label": "Simulate rollback to previous release", "guidance": "Confirm failures correlate with the recent deploy. Check the rollback plan and verify recovery."},
    "upstream_failure": {"action": "enable_dependency_circuit_breaker", "label": "Simulate enabling dependency circuit breaker", "guidance": "Confirm dependency errors. Review fallback behavior, then check downstream recovery."},
    "queue_backlog": {"action": "scale_workers", "label": "Simulate increasing queue workers", "guidance": "Confirm sustained queue lag. Check downstream capacity and monitor lag after scaling."},
    "resource_saturation": {"action": "scale_service_replicas", "label": "Simulate increasing service replicas", "guidance": "Confirm CPU throttling and user impact. Review limits and verify latency."},
}
KNOWN_CODES = {"DB_POOL_EXHAUSTED", "VERSION_ERROR", "UPSTREAM_5XX", "QUEUE_LAG", "CPU_THROTTLE"}

class ToolRunner:
    """Only four read-only tools are available; each may run once."""
    def __init__(self, scenario):
        self.scenario = deepcopy(scenario)
        self.evidence = {}
        self.trace = []

    def call(self, name):
        if name not in TOOLS or name in self.evidence:
            raise ValueError("Unknown or repeated tool")
        start = perf_counter()
        if name == "metrics":
            data = self.scenario["metrics"]
        elif name == "events":
            # Raw text is intentionally excluded from observations. Only enumerated event codes are trusted.
            codes = [e["code"] for e in self.scenario["events"] if e["code"] in KNOWN_CODES]
            data = {"codes": codes, "untrusted_messages_ignored": sum(e["code"] not in KNOWN_CODES for e in self.scenario["events"])}
        elif name == "changes":
            data = self.scenario["changes"]
        else:
            data = RUNBOOKS
        data = deepcopy(data)
        self.evidence[name] = data
        self.trace.append({"tool": name, "status": "ok", "duration_ms": round((perf_counter() - start) * 1000, 3)})
        return deepcopy(data)

def _signals(evidence):
    m = evidence["metrics"]
    codes = set(evidence["events"]["codes"])
    age = evidence["changes"]["deploy_age_min"]
    matches = []
    if m["db_pool_pct"] >= 90 and "DB_POOL_EXHAUSTED" in codes:
        matches.append(("database_pressure", ["metrics", "events", "runbooks"], f"Pool {m['db_pool_pct']}% with a pool-exhaustion event."))
    if age is not None and 0 <= age <= 30 and "VERSION_ERROR" in codes:
        matches.append(("deployment_regression", ["metrics", "events", "changes", "runbooks"], f"Version error within {age} minutes of rollout."))
    if m["upstream_error_pct"] >= 15 and "UPSTREAM_5XX" in codes:
        matches.append(("upstream_failure", ["metrics", "events", "runbooks"], f"Dependency error rate {m['upstream_error_pct']}% with upstream failure event."))
    if m["queue_lag_min"] >= 5 and "QUEUE_LAG" in codes:
        matches.append(("queue_backlog", ["metrics", "events", "runbooks"], f"Queue lag {m['queue_lag_min']} minutes with a backlog event."))
    if m["cpu_pct"] >= 90 and "CPU_THROTTLE" in codes:
        matches.append(("resource_saturation", ["metrics", "events", "runbooks"], f"CPU {m['cpu_pct']}% with throttling event."))
    return matches

def analyze(scenario, planner=None):
    """Read complete evidence, classify only corroborated signals and issue a typed proposal.

    planner(available_tools, observed_evidence, scenario_summary) -> (tool, tokens).
    A planner may prioritize reads, never authorize actions, invent evidence, or skip checks.
    """
    start = perf_counter()
    runner = ToolRunner(scenario)
    tokens, fallbacks = 0, 0
    use_planner = planner is not None
    summary = {"service": scenario["service"], "alert": scenario["description"]}
    while len(runner.evidence) < len(TOOLS):
        available = [t for t in TOOLS if t not in runner.evidence]
        chosen = available[0]
        if use_planner:
            try:
                choice, count = planner(tuple(available), deepcopy(runner.evidence), deepcopy(summary))
                if isinstance(count, int) and not isinstance(count, bool):
                    tokens += max(0, count)
                if choice not in available:
                    raise ValueError("Planner chose unavailable tool")
                chosen = choice
            except Exception:
                fallbacks += 1
                use_planner = False  # circuit breaker: no repeated failed external calls
        elif planner:
            fallbacks += 1
        runner.call(chosen)
    ev = runner.evidence
    m = ev["metrics"]
    impacted = m["error_pct"] >= 2 or m["p95_ms"] >= 750 or m["queue_lag_min"] >= 5
    severity = "critical" if m["error_pct"] >= 10 else ("degraded" if impacted else "normal")
    signals = _signals(ev)
    proposal = None
    if not impacted:
        diagnosis, state = "healthy", "closed_no_action"
        explanation = "User-facing metrics are below the incident thresholds. Monitor; do not remediate."
        citations = ["metrics"]
    elif not signals:
        diagnosis, state = "inconclusive", "needs_review"
        explanation = "Impact detected, but no root cause has sufficient corroborating evidence. Escalate for investigation."
        citations = ["metrics", "events", "changes"]
    elif len(signals) > 1:
        diagnosis, state = "multiple_signals", "needs_review"
        explanation = "Multiple plausible causes: " + " ".join(s[2] for s in signals) + " Human investigation required."
        citations = list(dict.fromkeys(c for s in signals for c in s[1]))
    else:
        diagnosis, citations, explanation = signals[0]
        state = "awaiting_approval"
        rb = RUNBOOKS[diagnosis]
        proposal = {"action": rb["action"], "label": rb["label"], "guidance": rb["guidance"], "simulated": True}
        explanation += " A runbook-matched simulation is available for human review."
    return {
        "case_id": scenario["id"], "title": scenario["title"], "service": scenario["service"],
        "diagnosis": diagnosis, "state": state, "severity": severity, "explanation": explanation,
        "citations": citations, "proposal": proposal, "evidence": [{"id": k, "data": v} for k, v in ev.items()],
        "trace": runner.trace, "planner": "model-assisted" if planner else "deterministic",
        "model_tokens": tokens, "planner_fallbacks": fallbacks, "duration_ms": round((perf_counter() - start) * 1000, 3),
    }
