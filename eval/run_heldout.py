"""One-shot evaluation on the locked held-out set (eval/golden_heldout.jsonl). NEVER used for tuning.

    uv run python eval/run_heldout.py --confirm-final

Refuses to run twice (eval/.heldout_used) and refuses until the set has all 15 answerable questions: 5 written during development
in this project ("source": "internal") and >= 10 written independently of this codebase ("source": "user" or "independent",
the latter = written separately from the code and retrieval system, then added to the set).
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
    INDEPENDENT = {"user", "independent"}
    n_ind = sum(1 for g in ans if g.get("source") in INDEPENDENT)
    if len(ans) < 15 or n_ind < 10:
        sys.exit(f"Held-out set incomplete: {len(ans)} answerable ({n_ind} independent); need 15 incl. 10 independent.")
    index = Index()
    by_id = {c["chunk_id"]: c for c in index.chunks}
    names = list(dict.fromkeys(["bm25", "vector", "hybrid", DEFAULT_SYSTEM]))
    ranks = {n: retrieval_ranks(index, ans, CONFIGS[n]) for n in names}
    bchunks, bvecs = baseline_index()
    strict, lenient = baseline_ranks(index, ans, bchunks, bvecs)
    L = [f"# Held-out results (one-shot)\n\nRun date: {time.strftime('%Y-%m-%d')}. {len(ans)} answerable questions "
         f"({sum(1 for g in ans if g.get('source') == 'internal')} written during development, {n_ind} written separately from the code and retrieval system: "
         f"{sum(1 for g in ans if g.get('source') == 'independent')} labelled independent, {sum(1 for g in ans if g.get('source') == 'user')} labelled user) and {len(neg)} banking-adjacent unanswerable questions. "
         f"Default system: **{NAMES.get(DEFAULT_SYSTEM, DEFAULT_SYSTEM)}**; `MIN_VECTOR_SCORE` = {config.MIN_VECTOR_SCORE}. Nothing was tuned on this set.\n",
         "## Retrieval\n\n| System | hit@1 | hit@5 | hit@10 | MRR | s/query |\n|---|---|---|---|---|---|"]
    L[-1:] = ["## Retrieval\n", "| System | Questions | hit@1 | hit@5 | hit@10 | MRR | s/query |", "|---|---|---|---|---|---|---|"]
    systems = [(NAMES.get(n, n) + (" **(default)**" if n == DEFAULT_SYSTEM else ""), ranks[n][0], f"{ranks[n][1]:.2f}") for n in names]
    systems += [("Naive baseline (strict)", strict, ""), ("Naive baseline (lenient)", lenient, "")]
    for label, r, lat_s in systems:
        for typ in ("keyword", "paraphrase", "all"):
            sel = [g for g in ans if typ == "all" or g["type"] == typ]
            m = summarize([r[g["id"]] for g in sel])
            L.append(f"| {label} | {typ} (n={m['n']}) | {cnt(m, 1)} | {cnt(m, 5)} | {cnt(m, 10)} | {m['mrr']:.3f} | {lat_s if typ == 'all' else ''} |")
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
    types = {g["id"]: g["type"] for g in ans}
    L += ["\n## End-to-end (default system, quote-verified grounding, analyst role)\n", "| Metric | keyword | paraphrase | all |", "|---|---|---|---|"]
    def row(name, f):
        cells = []
        for typ in ("keyword", "paraphrase", "all"):
            sel = [r for r in rows if typ == "all" or types[r["id"]] == typ]
            cells.append(frac(sum(1 for r in sel if f(r)), len(sel)))
        L.append(f"| {name} | " + " | ".join(cells) + " |")
    row("Answered", lambda r: not r["refused"])
    row("Answered and cites an expected section", lambda r: not r["refused"] and r["cites"])
    row("Answered, cites expected section, quote verified", lambda r: not r["refused"] and r["cites"] and r["verified"])
    L += [f"| Banking-adjacent unanswerable questions refused (n/a by type) | | | {frac(sum(r['refused'] for r in negs), len(negs))} |",
          f"| Mean seconds per answer | | | {np.mean(lat):.1f} |"]
    L += ["\n## Per-question detail\n", "| id | source | type | refused | reason | cites expected | verified | question |\n|---|---|---|---|---|---|---|---|"]
    src = {g["id"]: g.get("source", "") for g in ans}
    L += [f"| {r['id']} | {src[r['id']]} | {types[r['id']]} | {r['refused']} | {r['reason'] or ''} | {r['cites']} | {r['verified']} | {r['question']} |" for r in rows]
    L += ["\n| id | refused | reason | question | answer (first 200 chars) |\n|---|---|---|---|---|"]
    L += [f"| {r['id']} | {r['refused']} | {r['reason'] or ''} | {r['question']} | {r['answer'].replace(chr(10), ' ')[:200]} |" for r in negs]
    (EVAL / "results_heldout.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    LOCK.write_text(time.strftime("%Y-%m-%d %H:%M"), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
