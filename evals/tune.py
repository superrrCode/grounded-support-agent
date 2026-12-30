"""Pick each mode's thresholds on the dev set, and only the dev set.

    python -m evals.tune      # writes app/thresholds.json

Objective: most dev cases passed; ties go to the setting with fewer wrong or
unsupported answers, then to the stricter setting. The sealed test set is never
loaded here.
"""
import itertools
import json

from app.agent import TUNED, Settings, build_agent
from evals.harness import load_set, run_case, summarise

GRID = {
    "keyword": {"min_coverage": [0.3, 0.4, 0.5, 0.6, 0.7]},
    "semantic": {"min_similarity": [round(0.5 + 0.02 * i, 2) for i in range(16)]},
    "hybrid": {"min_coverage": [0.5, 0.6, 0.7], "min_similarity": [round(0.6 + 0.02 * i, 2) for i in range(10)]},
    "hybrid_rerank": {"min_rerank": [x / 2 for x in range(-16, 9)], "min_margin": [0, 0.25, 0.5, 1, 2, 3]},
}


def tune(mode: str, cases: list[dict]) -> dict:
    best = None
    keys = list(GRID[mode])
    for values in itertools.product(*GRID[mode].values()):
        settings = Settings(mode=mode, **dict(zip(keys, values)))
        agent = build_agent(settings=settings)
        s = summarise([run_case(agent, c) for c in cases])
        score = (s["pass"]["k"], -s["unsupported_or_wrong_answers"]["k"], values)
        if best is None or score > best[0]:
            best = (score, dict(zip(keys, values)), s["pass"])
    print(f"{mode:14} dev pass {best[2]['k']}/{best[2]['n']}  {best[1]}")
    return best[1]


if __name__ == "__main__":
    dev = load_set("dev")
    chosen = {mode: tune(mode, dev) for mode in GRID}
    TUNED.write_text(json.dumps(chosen, indent=1) + "\n")
