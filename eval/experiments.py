"""Retrieval-only experiments for Step 5b (no answer generation). Writes eval/<out>.md.

    uv run python eval/experiments.py --grid fusion                 # DEV ONLY: sweep fusion weights, print table
    uv run python eval/experiments.py --systems hybrid,hybrid-w2    # dev + test table with latency for named systems

Systems with rewrite/rerank call the local LLM per query and are slow; their latency is reported.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compliance_copilot.retrieve import Index  # noqa: E402
from configs import CONFIGS, NAMES  # noqa: E402
from run_eval import EVAL, cnt, load_jsonl, retrieval_ranks, summarize  # noqa: E402


def table(index, answerable, systems, splits=("dev", "test")):
    L = []
    for split in splits:
        L.append(f"\n### {split.upper()}\n\n| System | Questions | hit@1 | hit@5 | hit@10 | MRR | s/query |\n|---|---|---|---|---|---|---|")
        for name in systems:
            sel_all = [g for g in answerable if g["split"] == split]
            ranks, lat = retrieval_ranks(index, sel_all, CONFIGS[name])
            for typ in ("keyword", "paraphrase", "all"):
                sel = [g for g in sel_all if typ == "all" or g["type"] == typ]
                m = summarize([ranks[g["id"]] for g in sel])
                L.append(f"| {NAMES.get(name, name)} | {typ} (n={m['n']}) | {cnt(m, 1)} | {cnt(m, 5)} | {cnt(m, 10)} | {m['mrr']:.3f} | {format(lat, '.2f') if typ == 'all' else ''} |")
            print("done", split, name, flush=True)
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--systems", default="")
    ap.add_argument("--grid", default="")
    ap.add_argument("--out", default="experiments")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    index = Index()
    answerable = [g for g in load_jsonl(EVAL / "golden.jsonl") if g["category"] == "answerable"]
    if a.grid == "fusion":      # DEV ONLY
        dev = [g for g in answerable if g["split"] == "dev"]
        rows = []
        for fusion in ("rrf", "norm"):
            for w in (0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0):       # weight on BM25 relative to vector (=1)
                cfg = dict(mode="hybrid", fusion=fusion, w_bm25=w, w_vec=1.0)
                ranks, _ = retrieval_ranks(index, dev, cfg)
                m = summarize(list(ranks.values()))
                rows.append((fusion, w, m))
                print(f"{fusion:5s} w_bm25={w:<5} hit@1={cnt(m,1)} hit@5={cnt(m,5)} hit@10={cnt(m,10)} mrr={m['mrr']:.3f}", flush=True)
        return
    systems = a.systems.split(",")
    md = f"# Retrieval experiments\n{table(index, answerable, systems)}\n"
    (EVAL / f"{a.out}.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
