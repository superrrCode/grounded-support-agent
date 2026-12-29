# Question sets

| File | Cases | Role | Who may look at it |
| --- | --- | --- | --- |
| `regression.jsonl` | 24 | Original fixture, run in CI to catch regressions | anyone |
| `dev.jsonl` | 27 | The **only** set used to choose thresholds | tuning |
| `heldout_v1.jsonl` | 24 | Held out on 29 Dec, then reported on, so it is no longer unseen | reporting |
| `stress.jsonl` | 54 | The Agent Report Card stress test (direct, reworded, out of scope, injection, orders, privacy) | reporting |
| `test_sealed_v2.jsonl` | 50 | Written and committed on 30 Dec **before** the round-2 fixes (vague, multi-topic, injection) were written or run. Final numbers for round 2 | final numbers only |
| `test_sealed.jsonl` | 48 | Round 1's sealed set; its failures were read on 29 Dec, so it is no longer unseen. Paraphrases, ambiguous, multi-topic, unanswerable, off-topic, adversarial and privacy cases | final numbers only |

`test_sealed.sha256` holds the hash of the sealed set at the commit that added it. `python -m evals.harness --verify` fails if the file has changed since, so a quietly edited test set is visible.

Rules: thresholds are picked on `dev` only. Any change made after looking at sealed-set results is listed in `docs/FAILURES.md` as post-hoc, and the sealed numbers from before the change are kept.
