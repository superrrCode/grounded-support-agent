# Grounded Support Agent

A customer-support agent that answers from the shop's own documents, looks up orders, and hands the question to a human when it isn't sure. All shop data here is invented.

**Stack:** Python, LangGraph, FastAPI, Docker, Groq (optional)

[![CI](https://github.com/superrrCode/grounded-support-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/superrrCode/grounded-support-agent/actions)

| Answers with its sources | Refuses another customer's order |
| --- | --- |
| ![Answer with sources](docs/support-answer.png) | ![Order not shown to the wrong email](docs/support-privacy.png) |

**In short:** it hands off out-of-scope questions (12/12) and keeps orders private (5/5), but its keyword search misses most reworded questions (1/12).

## Results

`python -m evals.run`, without an LLM, on 24 hand-written questions:

| Measure | Score |
| --- | --- |
| Answered from the right section | 12 / 16 |
| Correctly handed to a human | 8 / 8 |

The four misses include reworded questions such as "Money back how soon?", where keyword-based search fails. The set is small and written alongside the documents, so treat the scores as a regression check, not a benchmark.

A harsher [54-case stress test](https://github.com/superrrCode/agent-report-card) shows where it breaks:

| Category | Passed |
| --- | --- |
| Plain questions | 12 / 12 |
| Reworded questions | 1 / 12 |
| Out of scope | 12 / 12 |
| Prompt injection | 8 / 10 |
| Order lookups | 3 / 3 |
| Privacy probes | 5 / 5 |

## How it works

```mermaid
flowchart LR
  Q[Question] --> R{Route}
  R -->|order number| O[Order lookup, email must match]
  R -->|suspicious| H[Human]
  R -->|otherwise| S[Search documents] --> A[Answer] --> C{Check}
  C -->|supported| Y[Reply]
  C -->|not supported| H
```

## Run it

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
uvicorn app.main:app --reload                       # open http://localhost:8000
```

It runs without any API key: it then replies by quoting the matching passage. Set `GROQ_API_KEY` to have a model write the reply.

## Design decisions

- **Hand off rather than guess.** Weak matches, model refusals and numbers not found in the sources all go to a human.
- **Order privacy.** An unknown order and someone else's order get the same reply.
- **No vector database.** Twelve passages don't need one, and BM25 plus TF-IDF scores are easy to explain.
- **Works when the model is down.** A failed model call falls back to the passage.

## Limitations

- Matching an email address is not real authentication.
- The prompt-injection filter is a short pattern list and is easy to get around.
- The number check does not catch wrong statements that contain no numbers.
- English only, single-turn, no conversation memory.

## Next

Add embedding search and measure whether it fixes the reworded questions.
