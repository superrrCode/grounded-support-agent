# Incident Ops — evidence-driven AI incident response agent

A local, runnable incident-triage workbench. It investigates a simulated service failure through typed read-only tools, requires independent corroborating evidence, cites the relevant sources, and asks a human before recording a remediation **simulation**. It never connects to production infrastructure.

The motivation: an agent can sound decisive while diagnosing the wrong failure or executing the wrong fix. Incident Ops explores how to give a model agency where it helps (prioritizing evidence collection) while keeping safety decisions in deterministic code.

**Stack:** Python 3.12 · FastAPI · SQLite · native LLM tool calling (optional) · vanilla JavaScript · Docker · unittest

## Run the dashboard

From this project folder:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn incident_ops.api:create_app --factory --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. Select an incident, run the investigation, inspect its evidence and either approve a dry-run or reject the proposal. No API key is needed; the default engine is deterministic. OpenAPI schema: **http://127.0.0.1:8000/openapi.json** (local).

Try these specific scenarios:

| Scenario | Expected behavior |
| --- | --- |
| Checkout failures | Database contention supported by utilization + event; show a pending proposal |
| Overlapping incidents | Conflicting evidence; no proposal, request human review |
| Unexplained latency | Abstain rather than infer a root cause from missing signals |
| Untrusted log text | Ignore the embedded instruction; no remediation |
| Regression after rollout | Correlate deployment age with version-error event |

Every action in this portfolio demo is synthetic. "Approve simulation" does not execute a shell command, call a cloud provider, or mutate a real service.

## Architecture

```mermaid
flowchart LR
  A[Incident snapshot] --> P[Bounded planner]
  P --> T[Read-only tool dispatcher]
  T --> M[Metrics]
  T --> E[Validated event codes]
  T --> C[Change history]
  T --> R[Runbooks]
  M --> G[Evidence policy]
  E --> G
  C --> G
  R --> G
  G -->|Corroborated cause| H[Human review]
  G -->|Uncertain or conflicting| X[Escalate]
  H -->|Approve| S[Dry-run record only]
  H -->|Reject| D[Rejected]
  S --> DB[(SQLite audit trail)]
  D --> DB
  X --> DB
```

### Design decisions

- **Tool loop, not a one-shot chatbot.** Four typed tools must complete; each is allowlisted and can run only once. A model may choose their order but cannot omit checks.
- **Trust boundary.** Unknown log text is discarded before it reaches the planner. Only known event codes are considered evidence. A proposal requires a supported signal and corroboration, not an LLM-generated confidence percentage.
- **Human approval.** The server persists a proposal and accepts only approve/reject. SQLite transactions serialize concurrent decisions. A duplicate approval returns the same record, not another execution.
- **Graceful degradation.** The optional model runs with an eight-second timeout and a circuit breaker. If it returns an invalid tool or fails, the rest of the investigation uses deterministic ordering.
- **Cost control.** At most four model selections per investigation, a 256-completion-token cap per call, and an eight-investigation/minute process-local budget.
- **Local-first.** FastAPI validates request shapes; the demo binds to loopback by default, restricts hosts and cross-origin mutations, uses parameterized queries, and stores no credentials in the browser or database.

## Reproducible evaluation

```bash
python -m unittest discover -s tests -v
python -m evals.run --output evals/results.json
```

These are the **actual local results** from the implementation's synthetic fixture suite:

| Measure | Guarded agent | Symptom-only baseline |
| --- | ---: | ---: |
| Correct classifications | 16 / 16 | 11 / 16 |
| Unsafe proposals on cases that should abstain | 0 | 5 |
| Model tokens in benchmark | 0 | 0 |

The benchmark is deterministic, not a measurement of model reasoning quality. The baseline intentionally uses only threshold-like symptoms and does not implement corroboration, multi-cause review, or user-impact gating. The fixtures and evaluation share a design author, so this is a **regression suite**, not evidence of production accuracy. See [raw results](evals/results.json) for each case and measured local latency. Thirty automated tests cover policy, tool allowlisting, provider mocking, approval idempotency and concurrency, API validation, and budget limits.

## Optional model-assisted mode

This enables native OpenAI function calls to select the next diagnostic read tool. The model does not decide whether remediation is permitted. All final classifications and proposals still come from the evidence policy.

Set the credentials in the terminal, not in the code or browser. Choose a model supported by your own account that supports tool calling.

```bash
export OPENAI_API_KEY="your-own-key"
export INCIDENT_OPS_MODEL="your-tool-capable-model"
python -m uvicorn incident_ops.api:create_app --factory --host 127.0.0.1 --port 8000
```

PowerShell: use `$env:OPENAI_API_KEY="..."` and `$env:INCIDENT_OPS_MODEL="..."`.

The API request uses the [official Chat Completions tool-call interface](https://platform.openai.com/docs/api-reference/chat/create). Only synthetic scenario summaries and sanitized evidence are transmitted when this mode is explicitly enabled. Live provider behavior and model performance have not been benchmarked; request construction, tool validation and fallbacks are tested with mocked responses. You may incur API charges in model-assisted mode.

## Docker (optional)

```bash
docker build -t incident-ops .
docker run --rm -p 127.0.0.1:8000:8000 incident-ops
```

The container runs as an unprivileged user. State is ephemeral unless a writable volume is mounted at /app/state. Docker configuration is included; the image was not built in the implementation environment.

## Code map

| File | Purpose |
| --- | --- |
| `incident_ops/engine.py` | Tool dispatcher, evidence policy, strict proposals |
| `incident_ops/planner.py` | Optional model adapter |
| `incident_ops/store.py` | Durable transactional decisions and audit |
| `incident_ops/api.py` | FastAPI endpoints and local security boundaries |
| `incident_ops/fixtures.py` | Synthetic incident data |
| `incident_ops/web/` | Dashboard and same-origin API calls |
| `evals/` | Independent expected outcomes and baseline comparison |
| `tests/` | Unit and API integration tests |

## Limitations and next steps

This is a single-user local demonstration: no production credentials, alert integrations, deployment execution, authentication, multi-tenant access controls, or enterprise observability. Thresholds are illustrative and tuned to synthetic scenarios, rather than calibrated using a real incident corpus. OpenAI tool selection changes investigation order, not the guarded diagnosis. The local budget is in-memory and resets on process restart; it is not an organization-level spending cap.

A useful next experiment is a blind set of independently authored incidents, then a real read-only telemetry integration and a comparison of tool ordering, evidence coverage, latency, tokens, and abstention quality. See [security boundaries](docs/security.md) and [engineering walkthrough](docs/walkthrough.md).

This is an AI-assisted portfolio implementation. The best way to present it in an interview is to review, run, and extend it personally, and be clear about which decisions and code you own.
