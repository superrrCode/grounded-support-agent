# Engineering walkthrough

## 90-second demo

1. Start the local server and open the dashboard.
2. Run **Checkout failures**: view metrics, event correlation, and the cited runbook.
3. Approve the simulation. Refresh the history and show the persisted state/audit.
4. Run **Overlapping incidents**: multiple supported causes force review and no proposal.
5. Run **Untrusted log text**: the text is discarded, the event counter remains visible, and no action appears.
6. Run the regression suite. Explain why 16/16 synthetic outcomes is not production accuracy.

## Explain these decisions

- Why collect independent sources instead of issuing a prompt and trusting its answer?
- Why must the model not control approval or edit the tool allowlist?
- What breaks if you remove the SQLite transaction? What about double-clicking approval?
- What does the simple baseline miss, and why is a separately authored blind eval necessary?
- What would a real telemetry provider change? Where would authentication, scoped permissions, redaction, and rollback belong?
- What latency and token usage would you measure once live model selection is enabled?

## Hands-on extensions

Pick one and implement it yourself before an interview:

- Add a new memory-pressure scenario with a documented threshold, corroborating event, runbook and regression case.
- Replace the fixed runbook catalog with retrieval over versioned runbook docs while retaining policy checks.
- Add an independently labeled test set with evaluation of false proposals and abstention, rather than only exact-match accuracy.
- Compare deterministic vs model-assisted ordering under a fixed time budget. Report measured results, not claims based on the synthetic benchmark.

A clear portfolio narrative is "I can explain and safely extend this implementation"; do not claim independent authorship or production experience that you do not have.
