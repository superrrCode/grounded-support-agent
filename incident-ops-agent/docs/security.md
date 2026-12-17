# Security boundaries and review

**Scope:** local synthetic-data portfolio demo, not a production service.

| Threat | Implemented control |
| --- | --- |
| Prompt injection through logs | Never pass free-form log messages to planner; validate known event codes |
| Model selects a dangerous or unavailable tool | Fixed read-only allowlist, schema validation, per-run call cap |
| Incorrect proposal | Corroboration and conservative abstention on missing or competing evidence |
| Side effect before approval | Proposal persisted pending; only explicit approve/reject; action is always simulated |
| Duplicate or conflicting approval | Transactional compare-state transition and idempotent repeated decision |
| SQL injection | Bound SQL parameters, static SQL statements |
| Arbitrary browser origin | Same-origin mutation check, trusted local hosts, no permissive CORS |
| Browser injection | Text-only DOM rendering, CSP, anti-framing and nosniff |
| Secrets in repository | Environment variables, ignore rules, empty example file, no external call by default |
| Model cost / downtime | Four read operations, bounded completion tokens, timeout, circuit breaker, process-local analysis rate limit |

## Deliberate gaps

- No authentication, role-based access, CSRF token, tenant isolation, tamper-evident audit, or TLS termination: only run on loopback or an isolated sandbox.
- The optional API credential remains in server memory; rotate it through your provider if exposed. Do not use a shared or production key.
- Rate limiting here protects the local process, not a public internet deployment. A public deployment needs authenticated per-user quotas, request-size limits, multi-process throttling, secrets management, redaction and infrastructure security.
- SQLite persistence is intended for local synthetic runs. No backups or retention controls are implemented.
- The published evaluation does not test live model behavior or arbitrary real-world injection. Dependencies require regular vulnerability scanning. A dependency scan alone cannot establish security.

No actual infrastructure action exists in the codebase. Before adding one, design a separately authorized executor with scoped workload identity, resource-specific allowlist, approvals tied to exact parameters, idempotency, audit signing, and rollback procedures.

## Dependency check

The pinned direct requirements and resolved dependencies were scanned with `pip-audit -r requirements.txt` during implementation. The tool reported no known vulnerabilities. This is a point-in-time result, not a security guarantee.
