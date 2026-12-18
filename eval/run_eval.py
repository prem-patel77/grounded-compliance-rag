"""Evaluation harness: retrieval metrics, refusal behaviour, role restriction, and a naive-baseline comparison.

    uv run python eval/run_eval.py --tune     # dev-only: print cosine scores used to choose MIN_VECTOR_SCORE
    uv run python eval/run_eval.py            # full run -> eval/results.md + eval/results.json

Golden set: eval/golden.jsonl (see its "split": dev is for tuning, test is the number to quote).
A retrieved chunk is a hit when it sits under any expected section path (prefix match, same doc_id).
Retrieval metrics are computed as the 'analyst' role (public documents only). No LLM is involved in them.
"""
import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
import requests

from compliance_copilot import config
from compliance_copilot.answer import answer
from compliance_copilot.retrieve import Index

EVAL = Path(__file__).resolve().parent
CACHE = EVAL / ".cache"
MODES = ("bm25", "vector", "hybrid")
KS = (1, 5, 10)
NAMES = {"bm25": "BM25", "vector": "Vector", "hybrid": "Hybrid (RRF)", "baseline": "Naive baseline"}


# ------------------------------------------------------------------ helpers
def load_golden():
    return [json.loads(l) for l in (EVAL / "golden.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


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
        out[f"hit@{k}"] = sum(1 for r in ranks if r and r <= k) / n if n else 0.0
    return out


def fmt(m):
    return f"{m['hit@1']:.2f} | {m['hit@5']:.2f} | {m['hit@10']:.2f} | {m['mrr']:.3f}"


# ------------------------------------------------------------------ threshold tuning (dev only)
def tune(index, golden):
    dev = [g for g in golden if g["split"] == "dev"]
    on = [(index.search(g["question"], "analyst", k=1, mode="vector")[0][1]["top_cosine"], g["id"]) for g in dev if g["category"] == "answerable"]
    off = [(index.search(g["question"], "analyst", k=1, mode="vector")[0][1]["top_cosine"], g["id"]) for g in dev if g["category"] == "off_topic"]
    print("DEV answerable top cosine (sorted):", [f"{s:.3f}" for s, _ in sorted(on)])
    print("DEV off-topic  top cosine (sorted):", [f"{s:.3f}" for s, _ in sorted(off)])
    lo, hi = max(s for s, _ in off), min(s for s, _ in on)
    print(f"max off-topic = {lo:.3f}, min answerable = {hi:.3f}")
    best = None
    for t in np.arange(0.40, 0.95, 0.005):
        acc = (np.mean([s >= t for s, _ in on]) + np.mean([s < t for s, _ in off])) / 2
        if best is None or acc > best[0] + 1e-9 or (abs(acc - best[0]) < 1e-9 and t > best[1] and False):
            best = (acc, t)
    cand = [t for t in np.arange(0.40, 0.95, 0.005)
            if (np.mean([s >= t for s, _ in on]) + np.mean([s < t for s, _ in off])) / 2 >= best[0] - 1e-9]
    print(f"balanced accuracy {best[0]:.3f} for thresholds in [{min(cand):.3f}, {max(cand):.3f}]; midpoint {np.mean([min(cand), max(cand)]):.3f}")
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
    order = np.argsort(-(vecs @ qv))[:k]
    return [chunks[i] for i in order]


# ------------------------------------------------------------------ main run
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tune", action="store_true")
    ap.add_argument("--no-e2e", action="store_true", help="skip LLM-based end-to-end checks")
    ap.add_argument("--reuse-e2e", action="store_true", help="recompute retrieval metrics but keep the LLM-based results from the previous results.json")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    golden = load_golden()
    index = Index()
    by_id = {c["chunk_id"]: c for c in index.chunks}
    if args.tune:
        return tune(index, golden)

    answerable = [g for g in golden if g["category"] == "answerable"]
    res = {"threshold": config.MIN_VECTOR_SCORE, "retrieval": {}, "misses": {}, "e2e": [], "off_topic": [], "restricted": [], "baseline": {}}

    # ---- retrieval metrics (no LLM)
    ranks = {m: {} for m in MODES}
    for g in answerable:
        for m in MODES:
            hits = index.search(g["question"], "analyst", k=10, mode=m)
            ranks[m][g["id"]] = first_rank([chunk_hit(c, g["expected"]) for c, _ in hits])
        print("retrieval", g["id"], flush=True)

    # ---- baseline retrieval
    bchunks, bvecs = baseline_index()
    exp_sh = {}
    for g in answerable:
        exp_sh[g["id"]] = [_shingles(c["text"]) for c in index.chunks if chunk_hit(c, g["expected"])]
    ranks["baseline"] = {}
    for g in answerable:
        hits = baseline_search(bchunks, bvecs, g["question"], 10)
        flags = []
        for _, text in hits:
            sh = _shingles(text)
            flags.append(any(e and (len(e & sh) / len(e) >= 0.6 or (len(sh) >= 6 and len(e & sh) / len(sh) >= 0.8))
                             for e in exp_sh[g["id"]]))
        ranks["baseline"][g["id"]] = first_rank(flags)
    res["baseline"]["n_chunks"] = len(bchunks)

    for system in ranks:
        for split in ("dev", "test"):
            for typ in ("keyword", "paraphrase", "all"):
                sel = [g for g in answerable if g["split"] == split and (typ == "all" or g["type"] == typ)]
                res["retrieval"][f"{system}|{split}|{typ}"] = summarize([ranks[system][g["id"]] for g in sel])
    for m in ("hybrid", "bm25", "vector"):
        res["misses"][m] = [{"id": g["id"], "split": g["split"], "type": g["type"], "question": g["question"], "rank": ranks[m][g["id"]]}
                            for g in answerable if not ranks[m][g["id"]] or ranks[m][g["id"]] > 5]

    # ---- baseline: no RBAC, no refusal gate. Exposure of the restricted doc + "I don't know" on off-topic
    restricted = [g for g in golden if g["category"] == "restricted"]
    off = [g for g in golden if g["category"] == "off_topic"]
    res["baseline"]["restricted_exposed"] = {}
    old = json.loads((EVAL / "results.json").read_text(encoding="utf-8")) if args.reuse_e2e else None
    if old:
        for k in ("off_topic", "restricted", "e2e"):
            res[k] = old[k]
        res["baseline"]["off_topic"] = old["baseline"]["off_topic"]
        res["baseline"]["restricted_exposed"] = old["baseline"]["restricted_exposed"]
    for g in [] if old else restricted:
        top3 = baseline_search(bchunks, bvecs, g["question"], 3)
        res["baseline"]["restricted_exposed"][g["id"]] = any(d == "SYN-INT-001" for d, _ in top3)
    res["baseline"].setdefault("off_topic", {})
    if not args.no_e2e and not old:
        for g in off:
            ctx = "\n\n".join(t for _, t in baseline_search(bchunks, bvecs, g["question"], 3))
            prompt = f"""Answer the question using ONLY the context below. If the quesstion isn't in the context, say "I don't know".

    Context:
    {ctx}

    Question: {g['question']}"""
            from compliance_copilot.embed import ask_llm
            a = ask_llm(prompt)
            res["baseline"]["off_topic"][g["id"]] = {"refused": "don't know" in a.lower() or "do not know" in a.lower(), "answer": a[:160]}
            print("baseline off-topic", g["id"], flush=True)

    # ---- refusal + role restriction + end-to-end (LLM)
    if not args.no_e2e and not old:
        for g in off:
            for m in MODES:
                r = answer(index, g["question"], "analyst", m)
                res["off_topic"].append({"id": g["id"], "split": g["split"], "mode": m, "refused": r["refused"]})
            print("off-topic", g["id"], flush=True)
        syn_texts = {c["text"] for c in index.chunks if c["doc_id"] == "SYN-INT-001"}
        for g in restricted:
            for role in config.ROLES:
                for m in MODES:
                    r = answer(index, g["question"], role, m)
                    cited = [by_id[c["chunk_id"]] for c in r["citations"]]
                    res["restricted"].append({"id": g["id"], "split": g["split"], "role": role, "mode": m, "refused": r["refused"],
                                              "cites_expected": any(chunk_hit(c, g["expected"]) for c in cited),
                                              "leaked_restricted_text": role != "compliance-officer" and any(t in syn_texts for t in r["contexts"])})
            print("restricted", g["id"], flush=True)
        for g in answerable:
            r = answer(index, g["question"], "analyst", "hybrid")
            cited = [by_id[c["chunk_id"]] for c in r["citations"]]
            res["e2e"].append({"id": g["id"], "split": g["split"], "type": g["type"], "refused": r["refused"],
                               "cites_expected": any(chunk_hit(c, g["expected"]) for c in cited), "answer": r["answer"][:300]})
            print("e2e", g["id"], flush=True)

    (EVAL / "results.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    (EVAL / "results.md").write_text(render(res, golden, args.no_e2e), encoding="utf-8")
    print((EVAL / "results.md").read_text(encoding="utf-8"))


def _rate(rows, key):
    return f"{sum(1 for r in rows if r[key])}/{len(rows)}" if rows else "n/a"


def render(res, golden, no_e2e):
    L = []
    nq = {s: {t: sum(1 for g in golden if g["category"] == "answerable" and g["split"] == s and (t == "all" or g["type"] == t)) for t in ("keyword", "paraphrase", "all")} for s in ("dev", "test")}
    L.append(f"# Evaluation results\n\nGolden set: `eval/golden.jsonl` ({sum(1 for g in golden if g['category']=='answerable')} answerable, "
             f"{sum(1 for g in golden if g['category']=='off_topic')} off-topic, {sum(1 for g in golden if g['category']=='restricted')} role-restricted). "
             f"`MIN_VECTOR_SCORE` = {res['threshold']} (tuned on dev only). Retrieval is scored as the `analyst` role; a hit is any retrieved chunk under an expected section "
             f"(same document, section-path prefix). Naive baseline = `baseline/rag_baseline.py` recipe (blank-line chunks, embeddings only, no metadata, no RBAC) over "
             f"{res['baseline']['n_chunks']} chunks; its hit means the retrieved paragraph either contains >=60% of an expected chunk's 6-word shingles or lies >=80% inside the expected section's text (so small paragraphs are not penalised for being smaller than our chunks).\n")
    for split, title in (("test", "TEST split (headline numbers)"), ("dev", "DEV split (used for tuning; shown separately)")):
        L.append(f"## Retrieval - {title}\n\n| System | Questions | n | hit@1 | hit@5 | hit@10 | MRR |\n|---|---|---|---|---|---|---|")
        for system in ("bm25", "vector", "hybrid", "baseline"):
            for typ in ("keyword", "paraphrase", "all"):
                m = res["retrieval"][f"{system}|{split}|{typ}"]
                L.append(f"| {NAMES[system]} | {typ} | {m['n']} | " + fmt(m).replace(" | ", " | ") + " |")
        L.append("")
    if not no_e2e:
        L.append("## Refusal and role restriction (end-to-end, LLM in the loop)\n")
        L.append("| Check | dev | test |\n|---|---|---|")
        for m in MODES:
            row = [r for r in res["off_topic"] if r["mode"] == m]
            L.append(f"| Off-topic refused ({NAMES[m]}) | {_rate([r for r in row if r['split']=='dev'], 'refused')} | {_rate([r for r in row if r['split']=='test'], 'refused')} |")
        bo = res["baseline"]["off_topic"]
        L.append(f"| Off-topic: naive baseline says \"I don't know\" | {sum(1 for k,v in bo.items() if v['refused'] and k in {g['id'] for g in golden if g['split']=='dev'})}/4 | {sum(1 for k,v in bo.items() if v['refused'] and k in {g['id'] for g in golden if g['split']=='test'})}/4 |")
        for m in MODES:
            for role in ("customer-service", "analyst"):
                rows = [r for r in res["restricted"] if r["mode"] == m and r["role"] == role]
                L.append(f"| Restricted Q refused for {role} ({NAMES[m]}) | {_rate([r for r in rows if r['split']=='dev'], 'refused')} | {_rate([r for r in rows if r['split']=='test'], 'refused')} |")
        for m in MODES:
            rows = [r for r in res["restricted"] if r["mode"] == m and r["role"] == "compliance-officer"]
            ok = lambda s: f"{sum(1 for r in rows if r['split']==s and not r['refused'] and r['cites_expected'])}/{sum(1 for r in rows if r['split']==s)}"
            L.append(f"| Restricted Q answered with correct citation for compliance-officer ({NAMES[m]}) | {ok('dev')} | {ok('test')} |")
        leaks = sum(1 for r in res["restricted"] if r["leaked_restricted_text"])
        L.append(f"| Restricted text present in non-compliance contexts (all runs) | {leaks} | {leaks} (total over both splits) |")
        be = res["baseline"]["restricted_exposed"]
        L.append(f"| Naive baseline returns the restricted policy in its top-3 (no RBAC) | {sum(v for k,v in be.items() if k in ('r01','r02'))}/2 | {sum(v for k,v in be.items() if k in ('r03','r04'))}/2 |")
        L.append("")
        L.append("## End-to-end answers on answerable questions (hybrid, analyst)\n\n| Split | Type | Answered (not refused) | Cites an expected section |\n|---|---|---|---|")
        for split in ("dev", "test"):
            for typ in ("keyword", "paraphrase", "all"):
                rows = [r for r in res["e2e"] if r["split"] == split and (typ == "all" or r["type"] == typ)]
                L.append(f"| {split} | {typ} | {sum(1 for r in rows if not r['refused'])}/{len(rows)} | {sum(1 for r in rows if r['cites_expected'])}/{len(rows)} |")
        L.append("\n'Cites an expected section' only checks that a cited chunk is in the right place; it does not judge whether the answer text is faithful (see Ragas, Step 6).\n")
    L.append("## Hybrid misses (not in top 5)\n\n| id | split | type | rank | question |\n|---|---|---|---|---|")
    for r in res["misses"]["hybrid"]:
        L.append(f"| {r['id']} | {r['split']} | {r['type']} | {r['rank'] or '>10'} | {r['question']} |")
    L.append("")
    return "\n".join(L)


if __name__ == "__main__":
    main()
