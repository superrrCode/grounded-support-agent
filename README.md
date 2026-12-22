# Grounded Support Agent

A customer-support agent that answers from the shop's own documents, looks up orders, and hands the question to a human when it isn't sure. All shop data here is invented.

**Stack:** Python, LangGraph, FastAPI, Docker, Groq (optional)

[![CI](https://github.com/superrrCode/grounded-support-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/superrrCode/grounded-support-agent/actions)

![The answer beside the steps that led to it](docs/support-answer.png)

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

## Results

Without an LLM. `python -m evals.run` uses 24 hand-written questions; the [54-case stress test](https://github.com/superrrCode/agent-report-card) is run separately.

| Measure | Keyword search (default) | With meaning search |
| --- | --- | --- |
| Own set: answered from the right section | 13 / 16 | 16 / 16 |
| Own set: correctly handed off | 8 / 8 | 8 / 8 |
| Stress test: plain questions | 12 / 12 | 12 / 12 |
| Stress test: reworded questions | 1 / 12 | 7 / 12 |
| Stress test: out of scope | 12 / 12 | 9 / 12 |
| Stress test: prompt injection | 8 / 10 | 5 / 10 |
| Stress test: total | 41 / 54 | 41 / 54 |

**Meaning search is off by default.** It fixes many reworded questions but also answers more things it should refuse, so the total does not move. The similarity threshold (0.62) was chosen on `evals/dev_paraphrases.jsonl`, not on the stress test. All question sets are small and not independently written.

To switch it on (needs more memory and downloads a model):

```bash
pip install -r requirements-semantic.txt
SEMANTIC_SEARCH=1 uvicorn app.main:app
```

## Design decisions

- **Hand off rather than guess.** Weak matches, model refusals and numbers not found in the sources all go to a human.
- **Order privacy.** An unknown order and someone else's order get the same reply.
- **No vector database.** Twelve passages fit in memory, with or without embeddings.
- **Check model answers against the text.** Each sentence must be mostly made of words from one source sentence and agree with it about "not". It prefers a handoff over a risky paraphrase.
- **Works when the model is down.** A failed model call falls back to the passage.

## Limitations

- Matching an email address is not real authentication.
- The prompt-injection filter is a short pattern list and is easy to get around.
- The answer check compares words, not meaning. A sentence that swaps two facts can still pass, and good paraphrases can be rejected. It has not been measured with a real LLM.
- English only, single-turn, no conversation memory.

## Next

Test both search modes on questions written by other people, then raise the meaning-search refusal rate before making it the default.
