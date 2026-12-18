"""Evaluation harness: retrieval metrics, refusal behaviour, role restriction, grounding checks, naive-baseline comparison.

    uv run python eval/run_eval.py --tune                       # dev-only: choose MIN_VECTOR_SCORE
    uv run python eval/run_eval.py                              # default systems, quote-verified grounding
    uv run python eval/run_eval.py --systems bm25,vector,hybrid --grounding quote,legacy --out results

Golden set: eval/golden.jsonl ("split": dev is for tuning, test is the number to quote). A retrieved chunk is a hit when it
sits under any expected section path (prefix match, same doc_id). Retrieval metrics are computed as the 'analyst' role
(public documents only) with no LLM involved, unless the system itself uses one (rewrite / rerank).
The locked held-out set (eval/golden_heldout.jsonl) is NOT read here; see eval/run_heldout.py.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

import numpy as np
import requests

from compliance_copilot import config
from compliance_copilot.answer import answer
from compliance_copilot.retrieve import Index

sys.path.insert(0, str(Path(__file__).resolve().parent))
from configs import CONFIGS, NAMES  # noqa: E402

EVAL = Path(__file__).resolve().parent
CACHE = EVAL / ".cache"
KS = (1, 5, 10)


# ------------------------------------------------------------------ helpers
def load_jsonl(path):
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]


def chunk_hit(chunk, expected):
    return any(chunk["doc_id"] == e["doc_id"] and chunk["section"].startswith(e["section"]) for e in expected)


def first_rank(flags):
    for i, f in enumerate(flags, 1):
        if f:
            return i
    return None


def summarize(ranks):
    n = len(ranks)
    out = {"n": n, "mrr": sum(1 / r for r in ranks if r) / n if n else 0.0}
    for k in KS:
        out[f"hit@{k}"] = sum(1 for r in ranks if r and r <= k)
    return out


def cnt(m, k):
    return f"{m[f'hit@{k}']}/{m['n']} ({m[f'hit@{k}'] / m['n']:.2f})" if m["n"] else "n/a"


def frac(a, b):
    return f"{a}/{b} ({a / b:.2f})" if b else "n/a"


def retrieval_ranks(index, items, cfg, role="analyst"):
    """-> ({id: first_rank or None}, mean_latency_seconds)"""
    opts = {k: v for k, v in cfg.items() if k != "mode"}
    ranks, times = {}, []
    from compliance_copilot.retrieve import _qvec
    for g in items:          # warm the query-embedding cache so latency reflects the retrieval pipeline itself
        _qvec(g["question"])
    for g in items:
        t = time.perf_counter()
        hits = index.search(g["question"], role, k=10, mode=cfg["mode"], **opts)
        times.append(time.perf_counter() - t)
        ranks[g["id"]] = first_rank([chunk_hit(c, g["expected"]) for c, _ in hits])
    return ranks, float(np.mean(times))


# ------------------------------------------------------------------ threshold tuning (dev only)
def tune(index, golden):
    dev = [g for g in golden if g["split"] == "dev"]
    top = lambda g: index.search(g["question"], "analyst", k=1, mode="vector")[0][1]["top_cosine"]
    on = sorted((top(g), g["id"]) for g in dev if g["category"] == "answerable")
    off = sorted((top(g), g["id"]) for g in dev if g["category"] == "off_topic")
    print("DEV answerable top cosine:", [f"{s:.3f}" for s, _ in on])
    print("DEV off-topic  top cosine:", [f"{s:.3f}" for s, _ in off], [i for _, i in off][-3:])
    lo, hi = max(s for s, _ in off), min(s for s, _ in on)
    print(f"max off-topic = {lo:.3f}, min answerable = {hi:.3f}")
    ts = np.arange(0.40, 0.95, 0.005)
    acc = [(np.mean([s >= t for s, _ in on]) + np.mean([s < t for s, _ in off])) / 2 for t in ts]
    good = [t for t, a in zip(ts, acc) if a >= max(acc) - 1e-9]
    print(f"best balanced accuracy {max(acc):.3f} for thresholds in [{min(good):.3f}, {max(good):.3f}]; midpoint {np.mean([min(good), max(good)]):.3f}")
    print(f"(current config.MIN_VECTOR_SCORE = {config.MIN_VECTOR_SCORE})")


# ------------------------------------------------------------------ naive baseline (baseline/rag_baseline.py approach)
def _plain_text(path, kind):
    if kind == "pdf":
        from pypdf import PdfReader
        return "\n\n".join((p.extract_text() or "") for p in PdfReader(str(path)).pages)
    if kind == "html":
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(path.read_bytes(), "html.parser")
        root = soup.find("main") or soup
        for t in root(["script", "style"]):
            t.decompose()
        blocks = []
        for el in root.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "tr"]):
            if el.find_parent(["p", "li", "tr"]):
                continue
            blocks.append(" ".join(el.get_text(" ", strip=True).split()))
        return "\n\n".join(b for b in blocks if b)
    return path.read_text(encoding="utf-8")


def baseline_index():
    """Same recipe as baseline/rag_baseline.py: split on blank lines, embed raw text, cosine, no metadata, no RBAC."""
    CACHE.mkdir(exist_ok=True)
    manifest = json.loads(config.MANIFEST.read_text(encoding="utf-8"))
    chunks = []
    for fname, meta in manifest.items():
        p = config.RAW_DIR / fname
        kind = "pdf" if fname.endswith(".pdf") else "html" if fname.endswith(".html") else "md"
        chunks += [(meta["doc_id"], t.strip()) for t in _plain_text(p, kind).split("\n\n") if t.strip()]
    vec_path = CACHE / "baseline_vecs.npy"
    if vec_path.exists() and np.load(vec_path).shape[0] == len(chunks):
        vecs = np.load(vec_path)
    else:
        out = []
        for i in range(0, len(chunks), 16):
            r = requests.post(f"{config.OLLAMA}/api/embed", json={"model": config.EMBED_MODEL,
                              "input": [c[1] for c in chunks[i:i + 16]]}, timeout=600)
            r.raise_for_status()
            out.append(np.array(r.json()["embeddings"]))
            print(f"  baseline embed {min(i + 16, len(chunks))}/{len(chunks)}", flush=True)
        vecs = np.vstack(out)
        np.save(vec_path, vecs)
    return chunks, vecs / np.linalg.norm(vecs, axis=1, keepdims=True)


def _shingles(text, n=6):
    w = re.findall(r"[a-z0-9]+", text.lower())
    return {" ".join(w[i:i + n]) for i in range(max(0, len(w) - n + 1))}


def baseline_search(chunks, vecs, q, k=10):
    qv = requests.post(f"{config.OLLAMA}/api/embed", json={"model": config.EMBED_MODEL, "input": [q]}, timeout=120).json()["embeddings"][0]
    qv = np.array(qv) / np.linalg.norm(qv)
    return [chunks[i] for i in np.argsort(-(vecs @ qv))[:k]]


def baseline_ranks(index, items, bchunks, bvecs):
    """Two scoring rules. strict: the retrieved paragraph contains >=60% of an expected chunk's shingles.
    lenient (added AFTER seeing the strict numbers, because blank-line paragraphs are smaller than our chunks):
    strict OR the paragraph lies >=80% inside an expected chunk (and has >= 6 shingles)."""
    strict, lenient = {}, {}
    for g in items:
        exp = [_shingles(c["text"]) for c in index.chunks if chunk_hit(c, g["expected"])]
        s_flags, l_flags = [], []
        for _, text in baseline_search(bchunks, bvecs, g["question"], 10):
            sh = _shingles(text)
            s = any(e and len(e & sh) / len(e) >= 0.6 for e in exp)
            s_flags.append(s)
            l_flags.append(s or any(len(sh) >= 6 and len(e & sh) / len(sh) >= 0.8 for e in exp))
        strict[g["id"]], lenient[g["id"]] = first_rank(s_flags), first_rank(l_flags)
    return strict, lenient


BASELINE_PROMPT = """Answer the question using ONLY the context below. If the quesstion isn't in the context, say "I don't know".

    Context:
    {ctx}

    Question: {q}"""


# ------------------------------------------------------------------ main run
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tune", action="store_true")
    ap.add_argument("--systems", default="bm25,vector,hybrid", help="comma list of names from eval/configs.py (retrieval table)")
    ap.add_argument("--e2e-system", default="hybrid", help="system used for the LLM end-to-end checks")
    ap.add_argument("--grounding", default="quote", help="comma list: quote and/or legacy")
    ap.add_argument("--no-e2e", action="store_true")
    ap.add_argument("--out", default="results", help="basename in eval/ for .md/.json")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    golden = load_jsonl(EVAL / "golden.jsonl")
    index = Index()
    by_id = {c["chunk_id"]: c for c in index.chunks}
    if args.tune:
        return tune(index, golden)

    answerable = [g for g in golden if g["category"] == "answerable"]
    off = [g for g in golden if g["category"] == "off_topic"]
    restricted = [g for g in golden if g["category"] == "restricted"]
    systems = args.systems.split(",")
    res = {"threshold": config.MIN_VECTOR_SCORE, "systems": systems, "retrieval": {}, "latency": {}, "misses": {},
           "e2e": {}, "off_topic": {}, "restricted": {}, "baseline": {}}

    ranks = {}
    for name in systems:
        ranks[name], res["latency"][name] = retrieval_ranks(index, answerable, CONFIGS[name])
        print("retrieval", name, f"{res['latency'][name]:.2f}s/query", flush=True)
    bchunks, bvecs = baseline_index()
    ranks["baseline_strict"], ranks["baseline_lenient"] = baseline_ranks(index, answerable, bchunks, bvecs)
    res["baseline"]["n_chunks"] = len(bchunks)
    for system in ranks:
        for split in ("dev", "test"):
            for typ in ("keyword", "paraphrase", "all"):
                sel = [g for g in answerable if g["split"] == split and (typ == "all" or g["type"] == typ)]
                res["retrieval"][f"{system}|{split}|{typ}"] = summarize([ranks[system][g["id"]] for g in sel])
    for name in systems:
        res["misses"][name] = [{"id": g["id"], "split": g["split"], "type": g["type"], "question": g["question"], "rank": ranks[name][g["id"]]}
                               for g in answerable if not ranks[name][g["id"]] or ranks[name][g["id"]] > 5]

    # baseline: no RBAC and no refusal gate -> exposure of the restricted doc, and its own "I don't know" behaviour
    from compliance_copilot.embed import ask_llm
    res["baseline"]["restricted_exposed"] = {g["id"]: any(d == "SYN-INT-001" for d, _ in baseline_search(bchunks, bvecs, g["question"], 3)) for g in restricted}
    bo_path = CACHE / "baseline_offtopic.json"
    bo = json.loads(bo_path.read_text(encoding="utf-8")) if bo_path.exists() else {}
    if not args.no_e2e:
        for g in off:
            if g["id"] not in bo:
                ctx = "\n\n".join(t for _, t in baseline_search(bchunks, bvecs, g["question"], 3))
                a = ask_llm(BASELINE_PROMPT.format(ctx=ctx, q=g["question"]))
                bo[g["id"]] = {"refused": "don't know" in a.lower() or "do not know" in a.lower(), "answer": a[:160]}
                print("baseline off-topic", g["id"], flush=True)
        bo_path.write_text(json.dumps(bo), encoding="utf-8")
    res["baseline"]["off_topic"] = {k: v for k, v in bo.items() if k in {g["id"] for g in off}}

    if not args.no_e2e:
        cfg = CONFIGS[args.e2e_system]
        opts = {k: v for k, v in cfg.items() if k != "mode"}
        syn_texts = {c["text"] for c in index.chunks if c["doc_id"] == "SYN-INT-001"}
        res["e2e_system"] = args.e2e_system
        for grounding in args.grounding.split(","):
            def ask(q, role):
                t = time.perf_counter()
                r = answer(index, q, role, cfg["mode"], grounding=grounding, **opts)
                r["latency"] = time.perf_counter() - t
                return r
            rows = []
            for g in answerable:
                r = ask(g["question"], "analyst")
                cited = [by_id[c["chunk_id"]] for c in r["citations"]]
                rows.append({"id": g["id"], "split": g["split"], "type": g["type"], "refused": r["refused"],
                             "reason": r["refusal_reason"], "cites_expected": any(chunk_hit(c, g["expected"]) for c in cited),
                             "quotes_verified": bool(r["quotes_verified"]), "latency": r["latency"], "answer": r["answer"][:400]})
                print("e2e", grounding, g["id"], flush=True)
            res["e2e"][grounding] = rows
            res["off_topic"][grounding] = []
            for g in off:
                r = ask(g["question"], "analyst")
                res["off_topic"][grounding].append({"id": g["id"], "split": g["split"], "refused": r["refused"], "reason": r["refusal_reason"]})
            print("off-topic done", grounding, flush=True)
            res["restricted"][grounding] = []
            for g in restricted:
                for role in config.ROLES:
                    r = ask(g["question"], role)
                    cited = [by_id[c["chunk_id"]] for c in r["citations"]]
                    res["restricted"][grounding].append({
                        "id": g["id"], "split": g["split"], "role": role, "refused": r["refused"],
                        "cites_expected": any(chunk_hit(c, g["expected"]) for c in cited), "quotes_verified": bool(r["quotes_verified"]),
                        "leaked_restricted_text": role != "compliance-officer" and any(t in syn_texts for t in r["contexts"])})
            print("restricted done", grounding, flush=True)

    (EVAL / f"{args.out}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    (EVAL / f"{args.out}.md").write_text(render(res, golden), encoding="utf-8")
    print((EVAL / f"{args.out}.md").read_text(encoding="utf-8"))


def render(res, golden):
    L = []
    cat = lambda c: sum(1 for g in golden if g["category"] == c)
    L.append(f"# Evaluation results\n\nGolden set `eval/golden.jsonl`: {cat('answerable')} answerable (15 dev / 15 test), {cat('off_topic')} off-topic "
             f"(dev includes banking-adjacent hard negatives), {cat('restricted')} role-restricted. `MIN_VECTOR_SCORE` = {res['threshold']} (tuned on dev only). "
             f"Retrieval is scored as the `analyst` role; a hit is any retrieved chunk under an expected section (same document, section-path prefix). "
             f"Counts are shown as hits/questions (fraction).\n\n"
             f"**Naive baseline** = the `baseline/rag_baseline.py` recipe (blank-line chunks, embeddings only, no metadata, no RBAC) over {res['baseline']['n_chunks']} chunks, "
             f"reported under two scoring rules. *Strict*: the retrieved paragraph contains >=60% of an expected chunk's 6-word shingles. "
             f"*Lenient*: strict, or the paragraph lies >=80% inside an expected chunk. **The lenient rule was added after I had seen the strict numbers**, "
             f"because the baseline's paragraphs are smaller than our chunks and the strict rule penalised that.\n")
    label = lambda s: NAMES.get(s, s)
    for split, title in (("test", "TEST split (headline)"), ("dev", "DEV split (used for tuning; shown separately)")):
        L.append(f"## Retrieval - {title}\n\n| System | Questions | hit@1 | hit@5 | hit@10 | MRR | s/query |\n|---|---|---|---|---|---|---|")
        for system in list(res["systems"]) + ["baseline_strict", "baseline_lenient"]:
            for typ in ("keyword", "paraphrase", "all"):
                m = res["retrieval"][f"{system}|{split}|{typ}"]
                lat = f"{res['latency'][system]:.2f}" if system in res["latency"] and typ == "all" else ""
                L.append(f"| {label(system)} | {typ} (n={m['n']}) | {cnt(m, 1)} | {cnt(m, 5)} | {cnt(m, 10)} | {m['mrr']:.3f} | {lat} |")
        L.append("")
    if res["e2e"]:
        L.append(f"## End-to-end checks (LLM in the loop; system = {label(res['e2e_system'])})\n")
        for grounding, rows in res["e2e"].items():
            L.append(f"### Grounding = `{grounding}`" + (" (model must quote the source verbatim; code verifies the quote)" if grounding == "quote" else " (citation tag only, no verification)"))
            L.append("\n| Split | Type | Answered | Cites expected section | Answered + cites expected + quote verified | Mean s/answer |\n|---|---|---|---|---|---|")
            for split in ("dev", "test"):
                for typ in ("keyword", "paraphrase", "all"):
                    sel = [r for r in rows if r["split"] == split and (typ == "all" or r["type"] == typ)]
                    n = len(sel)
                    full = frac(sum(1 for r in sel if not r["refused"] and r["cites_expected"] and r["quotes_verified"]), n) if grounding == "quote" else "n/a (no quote check)"
                    L.append(f"| {split} | {typ} | {frac(sum(1 for r in sel if not r['refused']), n)} | {frac(sum(1 for r in sel if r['cites_expected']), n)} | {full} | {np.mean([r['latency'] for r in sel]):.1f} |")
            reasons = {}
            for r in rows:
                if r["refused"]:
                    reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
            L.append(f"\nRefusals on answerable questions by reason: {reasons or 'none'}\n")
            ot = res["off_topic"][grounding]
            rs = res["restricted"][grounding]
            L.append("| Safety check | dev | test |\n|---|---|---|")
            for sp_rows, name in ((ot, "Off-topic / hard-negative questions refused"),):
                L.append(f"| {name} | {frac(sum(r['refused'] for r in sp_rows if r['split']=='dev'), sum(1 for r in sp_rows if r['split']=='dev'))} | {frac(sum(r['refused'] for r in sp_rows if r['split']=='test'), sum(1 for r in sp_rows if r['split']=='test'))} |")
            for role in ("customer-service", "analyst"):
                sel = [r for r in rs if r["role"] == role]
                L.append(f"| Restricted question refused for {role} | {frac(sum(r['refused'] for r in sel if r['split']=='dev'), sum(1 for r in sel if r['split']=='dev'))} | {frac(sum(r['refused'] for r in sel if r['split']=='test'), sum(1 for r in sel if r['split']=='test'))} |")
            sel = [r for r in rs if r["role"] == "compliance-officer"]
            ok = lambda s: frac(sum(1 for r in sel if r["split"] == s and not r["refused"] and r["cites_expected"]), sum(1 for r in sel if r["split"] == s))
            L.append(f"| Restricted question answered + correct citation for compliance-officer | {ok('dev')} | {ok('test')} |")
            L.append(f"| Restricted text found in a non-compliance role's context (all runs) | {sum(1 for r in rs if r['leaked_restricted_text'])} | (both splits) |")
            L.append("")
        bo = res["baseline"]["off_topic"]
        dev_ids = {g["id"] for g in golden if g["split"] == "dev"}
        L.append("### Naive baseline, same checks\n\n| Check | dev | test |\n|---|---|---|")
        L.append(f"| Off-topic: baseline replies \"I don't know\" | {frac(sum(1 for k,v in bo.items() if v['refused'] and k in dev_ids), sum(1 for k in bo if k in dev_ids))} | {frac(sum(1 for k,v in bo.items() if v['refused'] and k not in dev_ids), sum(1 for k in bo if k not in dev_ids))} |")
        be = res["baseline"]["restricted_exposed"]
        L.append(f"| Restricted policy returned in its top-3 (it has no RBAC) | {sum(v for k,v in be.items() if k in dev_ids)}/{sum(1 for k in be if k in dev_ids)} | {sum(v for k,v in be.items() if k not in dev_ids)}/{sum(1 for k in be if k not in dev_ids)} |\n")
    first = res["systems"][-1]
    L.append(f"## Misses of `{first}` (not in top 5)\n\n| id | split | type | rank | question |\n|---|---|---|---|---|")
    for r in res["misses"][first]:
        L.append(f"| {r['id']} | {r['split']} | {r['type']} | {r['rank'] or '>10'} | {r['question']} |")
    L.append("")
    return "\n".join(L)


if __name__ == "__main__":
    main()
