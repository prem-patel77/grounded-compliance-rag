"""One-shot evaluation on the locked held-out set (eval/golden_heldout.jsonl). NEVER used for tuning.

    uv run python eval/run_heldout.py --confirm-final

Refuses to run twice (eval/.heldout_used) and refuses until the set has all 15 answerable questions
(5 written during development + 10 written separately, marked "source": "user").
Reports the DEFAULT system from eval/configs.py plus the other systems and the naive baseline for context.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compliance_copilot import config  # noqa: E402
from compliance_copilot.answer import answer  # noqa: E402
from compliance_copilot.retrieve import Index  # noqa: E402
from configs import CONFIGS, DEFAULT_SYSTEM, NAMES  # noqa: E402
from run_eval import (EVAL, baseline_index, baseline_ranks, chunk_hit, cnt, frac, load_jsonl,  # noqa: E402
                      retrieval_ranks, summarize)

LOCK = EVAL / ".heldout_used"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--confirm-final", action="store_true", help="I understand this can be run only once and nothing may change afterwards")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if LOCK.exists():
        sys.exit(f"Held-out set was already used ({LOCK.read_text().strip()}). Not running again.")
    if not a.confirm_final:
        sys.exit("Pass --confirm-final. This run is one-shot.")
    items = load_jsonl(EVAL / "golden_heldout.jsonl")
    ans = [g for g in items if g["category"] == "answerable"]
    neg = [g for g in items if g["category"] == "off_topic"]
    if len(ans) < 15 or sum(1 for g in ans if g.get("source") == "user") < 10:
        sys.exit(f"Held-out set incomplete: {len(ans)} answerable ({sum(1 for g in ans if g.get('source') == 'user')} from the owner); need 15 incl. 10 from the owner.")
    index = Index()
    by_id = {c["chunk_id"]: c for c in index.chunks}
    names = list(dict.fromkeys(["bm25", "vector", "hybrid", DEFAULT_SYSTEM]))
    ranks = {n: retrieval_ranks(index, ans, CONFIGS[n]) for n in names}
    bchunks, bvecs = baseline_index()
    strict, lenient = baseline_ranks(index, ans, bchunks, bvecs)
    L = [f"# Held-out results (one-shot)\n\nRun date: {time.strftime('%Y-%m-%d')}. {len(ans)} answerable questions "
         f"({sum(1 for g in ans if g.get('source') == 'internal')} written during development, {sum(1 for g in ans if g.get('source') == 'user')} labelled user) and {len(neg)} banking-adjacent unanswerable questions. "
         f"Default system: **{NAMES.get(DEFAULT_SYSTEM, DEFAULT_SYSTEM)}**; `MIN_VECTOR_SCORE` = {config.MIN_VECTOR_SCORE}. Nothing was tuned on this set.\n",
         "## Retrieval\n\n| System | hit@1 | hit@5 | hit@10 | MRR | s/query |\n|---|---|---|---|---|---|"]
    for n in names:
        m = summarize(list(ranks[n][0].values()))
        L.append(f"| {NAMES.get(n, n)}{' **(default)**' if n == DEFAULT_SYSTEM else ''} | {cnt(m, 1)} | {cnt(m, 5)} | {cnt(m, 10)} | {m['mrr']:.3f} | {ranks[n][1]:.2f} |")
    for label, r in (("Naive baseline (strict)", strict), ("Naive baseline (lenient)", lenient)):
        m = summarize(list(r.values()))
        L.append(f"| {label} | {cnt(m, 1)} | {cnt(m, 5)} | {cnt(m, 10)} | {m['mrr']:.3f} | |")
    cfg = CONFIGS[DEFAULT_SYSTEM]
    opts = {k: v for k, v in cfg.items() if k != "mode"}
    rows, lat = [], []
    for g in ans:
        t = time.perf_counter()
        r = answer(index, g["question"], "analyst", cfg["mode"], **opts)
        lat.append(time.perf_counter() - t)
        cited = [by_id[c["chunk_id"]] for c in r["citations"]]
        rows.append({"id": g["id"], "refused": r["refused"], "reason": r["refusal_reason"], "cites": any(chunk_hit(c, g["expected"]) for c in cited),
                     "verified": bool(r["quotes_verified"]), "question": g["question"], "answer": r["answer"][:300]})
        print("e2e", g["id"], flush=True)
    negs = []
    for g in neg:
        r = answer(index, g["question"], "analyst", cfg["mode"], **opts)
        negs.append({"id": g["id"], "refused": r["refused"], "reason": r["refusal_reason"], "question": g["question"], "answer": r["answer"][:200]})
        print("neg", g["id"], flush=True)
    L += ["\n## End-to-end (default system, quote-verified grounding, analyst role)\n", "| Metric | Result |", "|---|---|",
          f"| Answered | {frac(sum(not r['refused'] for r in rows), len(rows))} |",
          f"| Answered and cites an expected section | {frac(sum(not r['refused'] and r['cites'] for r in rows), len(rows))} |",
          f"| Answered, cites expected section, quote verified | {frac(sum(not r['refused'] and r['cites'] and r['verified'] for r in rows), len(rows))} |",
          f"| Banking-adjacent unanswerable questions refused | {frac(sum(r['refused'] for r in negs), len(negs))} |",
          f"| Mean seconds per answer | {np.mean(lat):.1f} |"]
    L += ["\n## Per-question detail\n", "| id | refused | reason | cites expected | question |\n|---|---|---|---|---|"]
    L += [f"| {r['id']} | {r['refused']} | {r['reason'] or ''} | {r['cites']} | {r['question']} |" for r in rows]
    L += ["\n| id | refused | reason | question | answer (first 200 chars) |\n|---|---|---|---|---|"]
    L += [f"| {r['id']} | {r['refused']} | {r['reason'] or ''} | {r['question']} | {r['answer'].replace(chr(10), ' ')[:200]} |" for r in negs]
    (EVAL / "results_heldout.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    LOCK.write_text(time.strftime("%Y-%m-%d %H:%M"), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
