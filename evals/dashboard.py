"""Turn results/latest.json into a static comparison page: docs/index.html.

    python -m evals.dashboard

No JavaScript framework and no external requests, so it works on GitHub Pages and
offline. Every number on the page comes from the JSON; nothing is typed in by hand.
"""
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LABEL = {"keyword": "Keyword (BM25 + TF-IDF)", "semantic": "Semantic (bge-small)",
         "hybrid": "Hybrid (keyword + semantic)", "hybrid_rerank": "Hybrid + reranker (bge-reranker-v2-m3)"}
METRICS = [("pass", "Cases passed"), ("answer_correct", "Answerable: correct answer"),
           ("retrieval_hit_at_1", "Retrieval hit@1"), ("handoff_recall", "Should hand off: did"),
           ("unsupported_or_wrong_answers", "Answers that were wrong or should not exist")]
SET_NOTE = {"test_sealed_v2": "Sealed test v2 (round 2): committed before the round-2 fixes were written",
            "test_sealed": "Sealed test v1 (round 1): its failures shaped round 2, so it is no longer unseen",
            "llm_test_sealed_v2": "Sealed test v2, LLM-written answers (after the grounding fix)",
            "stress": "Agent Report Card stress test (54 cases)",
            "heldout_v1": "First held-out set (seen once before this round)",
            "regression": "Original regression fixture", "llm_test_sealed": "Sealed test, LLM-written answers"}


def pct(r):
    return "–" if r["rate"] is None else f"{r['k']}/{r['n']}"


def bar(r, bad=False):
    if r["rate"] is None:
        return ""
    lo, hi = r["ci95"]
    colour = "var(--bad)" if bad else "var(--good)"
    return (f'<span class="bar" title="95% range {lo:.0%}–{hi:.0%}"><i style="width:{r["rate"] * 100:.0f}%;'
            f'background:{colour}"></i><s style="left:{lo * 100:.0f}%;width:{(hi - lo) * 100:.0f}%"></s></span>')


def table(runs, set_name):
    rows = [r for r in runs if r["set"] == set_name]
    if not rows:
        return ""
    head = "".join(f"<th>{LABEL.get(r['mode'], r['mode'])}</th>" for r in rows)
    body = ""
    for key, name in METRICS:
        cells = "".join(f"<td>{pct(r['summary'][key])} {bar(r['summary'][key], key.startswith('unsupported'))}</td>"
                        for r in rows)
        body += f"<tr><th scope=row>{name}</th>{cells}</tr>"
    cats = list(rows[0]["summary"]["categories"])
    for c in cats:
        cells = "".join(f"<td>{pct(r['summary']['categories'][c])}</td>" for r in rows)
        body += f"<tr class=cat><th scope=row>· {c.replace('_', ' ')}</th>{cells}</tr>"
    lat = "".join(f"<td>{r['summary']['latency_ms']['p50']} / {r['summary']['latency_ms']['p95']} ms</td>" for r in rows)
    cost = "".join(f"<td>{r['summary']['tokens']:,} tok · ${r['summary']['cost_usd']}</td>" for r in rows)
    body += f"<tr><th scope=row>Latency p50 / p95</th>{lat}</tr><tr><th scope=row>Tokens · cost</th>{cost}</tr>"
    return (f"<section><h2>{html.escape(SET_NOTE.get(set_name, set_name))}</h2>"
            f"<div class=scroll><table><thead><tr><th></th>{head}</tr></thead><tbody>{body}</tbody></table></div></section>")


def failures(runs, mode, set_name):
    run = next((r for r in runs if r["mode"] == mode and r["set"] == set_name), None)
    if not run:
        return ""
    items = "".join(f"<tr><td>{html.escape(x['category'])}</td><td>{html.escape(x['question'])}</td>"
                    f"<td>{html.escape(x['fail'])}</td><td>{html.escape(str(x['why']))}</td></tr>"
                    for x in run["rows"] if x["fail"])
    return (f"<section><h2>Every failure: {LABEL.get(mode, mode)} on the sealed test</h2><div class=scroll><table>"
            f"<thead><tr><th>Category</th><th>Question</th><th>What went wrong</th><th>Agent's reason</th></tr></thead>"
            f"<tbody>{items}</tbody></table></div></section>")


def build(results: dict) -> str:
    runs = results["runs"]
    sets = [s for s in ("test_sealed_v2", "llm_test_sealed_v2", "test_sealed", "llm_test_sealed", "stress",
                        "heldout_v1", "regression")
            if any(r["set"] == s for r in runs)]
    return f"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Grounded Support Agent: evaluation results</title>
<style>:root{{--ink:#15213a;--soft:#56627a;--line:#d5dbe5;--good:#1f7a55;--bad:#b4472c;--paper:#f6f7f9}}
body{{margin:0;background:var(--paper);color:var(--ink);font:16px/1.5 system-ui,sans-serif}}
main{{max-width:1120px;margin:auto;padding:28px 18px}}h1{{font-size:30px;margin:0 0 6px}}h2{{font-size:18px;margin:28px 0 8px}}
p{{max-width:75ch;color:var(--soft)}}.scroll{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;background:#fff;font-size:14px}}
th,td{{border-bottom:1px solid var(--line);padding:7px 9px;text-align:left;vertical-align:top}}thead th{{font-size:13px}}
tr.cat th,tr.cat td{{color:var(--soft);font-size:13px}}.bar{{display:inline-block;position:relative;width:80px;height:8px;background:#e8ebf0;margin-left:6px;vertical-align:middle}}
.bar i{{position:absolute;left:0;top:0;bottom:0}}.bar s{{position:absolute;top:-3px;height:14px;border-left:1px solid #000;border-right:1px solid #000;opacity:.35}}
a{{color:#2447c9}}</style><main>
<h1>Grounded Support Agent: evaluation results</h1>
<p>Same questions, same grading, four retrieval modes. Thresholds were picked on the dev set only. Bars show the rate; the bracket is the 95% confidence range, which is wide because each category has 3–16 cases. Cost is $0 because every model runs locally; tokens are counted only when an LLM writes the answer.</p>
<p><a href="https://github.com/superrrCode/grounded-support-agent/tree/eval-cycle">Source</a> ·
<a href="https://github.com/superrrCode/grounded-support-agent/blob/eval-cycle/docs/FAILURES.md">Failure analysis</a> ·
<a href="https://github.com/superrrCode/grounded-support-agent/blob/eval-cycle/results/latest.json">Raw results</a></p>
{''.join(table(runs, s) for s in sets)}
{failures(runs, 'hybrid_rerank', 'test_sealed_v2')}
</main></html>"""


if __name__ == "__main__":
    results = json.loads((ROOT / "results" / "latest.json").read_text())
    for name in ("llm_v2.json", "llm.json"):
        extra = ROOT / "results" / name
        if extra.exists():
            results["runs"] += json.loads(extra.read_text())["runs"]
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "index.html").write_text(build(results))
    print("wrote docs/index.html")
