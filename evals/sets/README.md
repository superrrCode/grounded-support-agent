# Question sets

| File | Cases | Role | Who may look at it |
| --- | --- | --- | --- |
| `regression.jsonl` | 24 | Original fixture, run in CI to catch regressions | anyone |
| `dev.jsonl` | 27 | The **only** set used to choose thresholds | tuning |
| `heldout_v1.jsonl` | 24 | Held out on 29 Dec, then reported on, so it is no longer unseen | reporting |
| `stress.jsonl` | 54 | The Agent Report Card stress test (direct, reworded, out of scope, injection, orders, privacy) | reporting |
| `test_sealed.jsonl` | 48 | Written and committed **before any configuration was run on it**. Paraphrases, ambiguous, multi-topic, unanswerable, off-topic, adversarial and privacy cases | final numbers only |

`test_sealed.sha256` holds the hash of the sealed set at the commit that added it. `python -m evals.harness --verify` fails if the file has changed since, so a quietly edited test set is visible.

Rules: thresholds are picked on `dev` only. Any change made after looking at sealed-set results is listed in `docs/FAILURES.md` as post-hoc, and the sealed numbers from before the change are kept.
