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

Without an LLM. Three question sets live in `evals/`, plus the separate [54-case stress test](https://github.com/superrrCode/agent-report-card).

| Set | What it's for |
| --- | --- |
| `cases` (24) | Regression check, run in CI |
| `dev_paraphrases` (27) | The only set used to pick thresholds |
| `heldout` (24) | Written and committed before any tuning, never used to pick anything |

| Measure | Keyword search (default) | With meaning search + reranker |
| --- | --- | --- |
| Held-out: answered from the right section | 4 / 12 | 10 / 12 |
| Held-out: correctly handed off | 12 / 12 | 10 / 12 |
| Stress test: plain questions | 12 / 12 | 12 / 12 |
| Stress test: reworded questions | 1 / 12 | 5 / 12 |
| Stress test: out of scope | 12 / 12 | 10 / 12 |
| Stress test: prompt injection | 10 / 10 | 10 / 10 |
| Stress test: total | 43 / 54 | 45 / 54 |

Before this round both modes scored 41 / 54 on the stress test, and meaning search answered 3 out-of-scope and 5 injection questions it should have refused.

**What changed**

- **A reranker checks meaning matches.** Embeddings decide that "Do you ship to Germany?" is about shipping charges. A small cross-encoder reads the question and the passage together and scores whether the passage answers it. A meaning-only match must pass both. Threshold -9 was picked on the dev set (best combined score there).
- **Injection checks run before search, by family.** Overriding the rules, pulling out hidden instructions, fake system or admin messages, claims of authority, and "pretend/imagine" policy rewrites. Digits used as letters are turned back first, so "1gn0re" is caught. 6 / 6 held-out injections were handed off in both modes.

**Be careful with these numbers.** The sets are small (a dozen per category) and written by the same author as the documents. The stress-test injection cases were visible while the patterns were written, so 10 / 10 there is optimistic; the held-out 6 / 6 is the fairer figure. The reranker also cost two reworded questions that meaning search alone used to get.

Meaning search stays off by default: it answers far more real questions, but on the held-out set it also answered 2 of 12 it should have refused (it quoted the shipping policy for "Do you deliver to Australia?"). To switch it on (downloads two small models, no API key):

```bash
pip install -r requirements-semantic.txt
SEMANTIC_SEARCH=1 uvicorn app.main:app
SEMANTIC_SEARCH=1 python -m evals.run --set heldout
```

## Design decisions

- **Hand off rather than guess.** Weak matches, model refusals and numbers not found in the sources all go to a human.
- **Order privacy.** An unknown order and someone else's order get the same reply.
- **No vector database.** Twelve passages fit in memory, with or without embeddings.
- **Two models, both local.** Embeddings to find, a reranker to confirm. Each can be explained and neither needs a key or a vector database.
- **Check model answers against the text.** Each sentence must be mostly made of words from one source sentence and agree with it about "not". It prefers a handoff over a risky paraphrase.
- **Works when the model is down.** A failed model call falls back to the passage.

## Limitations

- Matching an email address is not real authentication.
- The prompt-injection filter is a pattern list grouped by family. It is harder to get around than before, but new phrasings will still get through.
- The answer check compares words, not meaning. A sentence that swaps two facts can still pass, and good paraphrases can be rejected. It has not been measured with a real LLM.
- English only, single-turn, no conversation memory.

## Next

Have people who haven't seen the documents write 50 questions, run both modes on them, and only then decide whether meaning search becomes the default.
