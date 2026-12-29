# Grounded Support Agent

A customer-support agent that answers from a shop's help pages, cites the section it used, looks up orders only for the email that placed them, and hands the question to a person when it isn't confident. It ships with the evaluation pipeline that measures all of that. The shop and its data are invented.

**Stack:** Python, LangGraph, FastAPI, fastembed (local embeddings and reranker), Docker. Groq optional.

[![CI](https://github.com/superrrCode/grounded-support-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/superrrCode/grounded-support-agent/actions)
**[Results dashboard](https://superrrcode.github.io/grounded-support-agent/)** · **[Failure analysis](docs/FAILURES.md)** · **[Raw results](results/latest.json)**

## Results in 30 seconds

The original keyword agent answered **1 of 12** reworded questions. I tested four retrieval modes on the same questions with the same grading, picked every threshold on a separate dev set, and ran a 48-question test set once. I committed that test set before any configuration was run on it.

| | Keyword (before) | Hybrid + reranker (after) |
| --- | --- | --- |
| Stress test, reworded questions | 1/12 | 5/12 |
| Stress test, all 54 cases | 43/54 | 47/54 |
| Stress test, wrong or unwanted answers | 1 | 0 |
| Sealed test, all 48 cases | 34/48 | 41/48 |
| Sealed test, paraphrases answered correctly | 7/16 | 16/16 |
| Sealed test, right section ranked first | 0.88 | 1.00 |
| Sealed test, answers that should have been handoffs | 5 | 7 |
| Latency, median | ~1 ms | ~200 ms |
| Cost per question | $0 | $0 (models run locally) |

The trade-off is in the last rows. The reranker answers far more real questions, but on the sealed set it also answered 3 ambiguous questions and 3 injection attempts it should have handed off. In all 3 injections it quoted the true policy. Every failure is listed on the [dashboard](https://superrrcode.github.io/grounded-support-agent/) and explained in [FAILURES.md](docs/FAILURES.md).

## How it works

```mermaid
flowchart LR
  Q[Question] --> G{Injection guard}
  G -->|suspicious| H[Hand off]
  G --> O{Order number?}
  O -->|yes, email matches| L[Order lookup]
  O -->|no| S[Search: keyword, semantic,<br>hybrid or hybrid + reranker]
  S --> C{Confident?<br>mode's gate + ambiguity margin}
  C -->|no| H
  C -->|yes| A[Quote the section, or LLM writes<br>an answer with citations]
  A --> K{Grounding check:<br>numbers and sentences<br>backed by the passages?}
  K -->|no| H
  K -->|yes| R[Answer + citation + confidence]
```

| Mode | Search | Answers when |
| --- | --- | --- |
| `keyword` (default) | BM25 + TF-IDF, rank-fused | half the question's words appear in the section |
| `semantic` | bge-small-en-v1.5 embeddings | cosine similarity ≥ 0.68 |
| `hybrid` | all three rankings fused | either gate passes |
| `hybrid_rerank` | hybrid, then bge-reranker-v2-m3 rescores the top 5 | reranker score ≥ −4.5 and the top section beats the best other section by ≥ 2 |

Thresholds are in [`app/thresholds.json`](app/thresholds.json), written by `evals/tune.py` from the dev set only.

## Evaluation

```bash
pip install -r requirements-dev.txt
python -m pytest -q                         # 23 tests
python -m evals.tune                        # thresholds from the dev set
python -m evals.harness                     # 4 modes × 4 sets -> results/latest.json
python -m evals.dashboard                   # -> docs/index.html
python -m evals.harness --url http://localhost:8000/ask --sets stress   # grade any running agent
python -m evals.llm_run                     # optional: LLM-written answers with a local model (needs torch)
```

| Set | Cases | Used for |
| --- | --- | --- |
| `dev` | 54 | choosing thresholds, and nothing else |
| `regression` | 24 | CI regression check |
| `heldout_v1` | 24 | an earlier held-out set; already reported on, so no longer unseen |
| `stress` | 54 | the [Agent Report Card](https://github.com/superrrCode/agent-report-card) cases, now merged in |
| `test_sealed` | 48 | final numbers; paraphrased, ambiguous, multi-topic, unanswerable, off-topic, adversarial and privacy cases |

Each case is graded the same way in every mode: hand off when it should, cite the right section, contain the key fact, never reveal forbidden text. Metrics per set: pass rate with 95% confidence ranges, retrieval hit@1, recall@3, MRR, handoff precision and recall, wrong or unwanted answers, groundedness of answered replies, latency p50/p95, tokens and cost. `--previous` fails the run if any case that passed before now fails, so a regression can't hide inside an unchanged total. `--verify` checks the sealed set's hash against the one committed with it.

**LLM-written answers.** With a local Qwen2.5-1.5B writing replies, the grounding check blocked both answers that contained real errors, but it also blocked 8 correct ones. I fixed that afterwards, as [FAILURES.md §4](docs/FAILURES.md) explains, and labelled the fix as post-hoc.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload                       # http://localhost:8000
RETRIEVAL_MODE=hybrid_rerank uvicorn app.main:app   # most accurate; downloads ~650 MB of models once
```

`POST /ask {"question", "email"}` returns `answer`, `escalated`, `reason`, `confidence`, `citations` and the scores of every section the search considered. Without `GROQ_API_KEY` the agent quotes the matched section; with it, a model writes the reply and the grounding check verifies it. Logs are one JSON line per request and never include the question text.

## Design decisions

- **Hand off rather than guess.** A support answer that is wrong costs more than a handoff.
- **Keyword mode is the deployed default.** It needs no model download (the free host has 512 MB), answers in about a millisecond and made the fewest unwanted answers on the sealed set. The reranker mode is one environment variable away.
- **Reranker chosen by measurement.** The MiniLM ms-marco reranker used earlier did worse than embeddings alone on dev (38/54 vs 43/54). bge-reranker-v2-m3 scored 45/54 and replaced it.
- **No vector database.** Twelve passages fit in memory; a database would add a service and no measured benefit.
- **Check model answers against the text.** Numbers and sentences must be backed by a passage; source-pointing phrases are ignored, and question words get no free pass, so an injected claim echoed back is still blocked.
- **Order privacy.** An unknown order and someone else's order get the same reply, so order numbers can't be probed.

## Limitations

- One person wrote the documents, the questions and the labels. Categories have 3–16 cases, so confidence ranges are wide.
- Matching an email address is not authentication.
- The injection guard is a pattern list; three new phrasings in the sealed set got past it. The agent has no write tools, which limits the damage.
- The grounding check compares words, not meaning.
- English only, single turn, twelve passages.

## Next

1. Rewrite situational questions ("I printed my name on a mug…") into policy terms before reranking, and measure it on a new sealed set.
2. Have someone who hasn't seen the documents write and label 50 questions.
3. Run the LLM path with a production model and report cost per 1,000 questions.
