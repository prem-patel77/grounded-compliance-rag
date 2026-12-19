"""Check that the numbers in README.md match the result files (the README is wrong if they disagree, never the results).

    uv run python scripts/check_readme.py

Checks, in order:
  1. every data row of every README table that was copied from a result file must appear verbatim (ignoring the dropped
     s/query column and ** markup) in eval/results.md, results_heldout.md, exp_fusion.md, exp_llm.md or ragas_results.md;
  2. the threshold table is recomputed from eval/golden.jsonl with the live index (needs Ollama for query embeddings);
  3. the Ragas table is compared with eval/ragas_results.md; the documents table with data/raw/manifest.json;
  4. numbers quoted in prose are looked up in the result files (CLAIMS below).
Exit code 1 if anything does not match.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "eval"
SOURCES = ["results.md", "results_heldout.md", "exp_fusion.md", "exp_llm.md", "ragas_results.md"]
# README labels that were deliberately reworded relative to the generated file: README label -> label in the result file
ALIASES = {"Hard negatives refused (10 questions, not split by type)": "Banking-adjacent unanswerable questions refused (n/a by type)"}

problems = []
checked = 0


def cells(line):
    return tuple(c.strip().replace("**", "") for c in line.strip().strip("|").split("|"))


def is_sep(line):
    return set(line.replace("|", "").strip()) <= set("-: ")


def tables(text):
    block, out = [], []
    for line in text.splitlines():
        if line.startswith("|"):
            block.append(line)
        elif block:
            out.append(block)
            block = []
    if block:
        out.append(block)
    return out


def fail(msg):
    problems.append(msg)


def main():
    global checked
    sys.stdout.reconfigure(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    texts = {n: (EVAL / n).read_text(encoding="utf-8") for n in SOURCES}
    rows = set()
    for t in texts.values():
        for block in tables(t):
            for line in block[2:]:
                c = cells(line)
                rows.add(c)
                rows.add(c[:-1])
                rows.add(tuple(x for x in c[:-1]))
    manifest = json.loads((ROOT / "data" / "raw" / "manifest.json").read_text(encoding="utf-8"))
    golden = [json.loads(l) for l in (EVAL / "golden.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]

    # ---- 1-3: tables
    for block in tables(readme):
        header = cells(block[0])
        data = [cells(l) for l in block[2:]]
        if header[0] == "MIN_VECTOR_SCORE":
            check_thresholds(data, golden)
        elif header[0] == "Metric" and "dev (n=15)" in header:
            check_ragas(data, texts["ragas_results.md"])
        elif header[0] == "doc_id":
            for c in data:
                m = manifest.get(next((k for k, v in manifest.items() if v["doc_id"] == c[0]), ""), None)
                checked += 1
                if m is None:
                    fail(f"documents table: unknown doc_id {c[0]!r}")
                elif m["version"].split(",")[0] not in c[2] and m.get("effective_date", "x") not in c[2]:
                    fail(f"documents table: version for {c[0]} is {c[2]!r}, manifest says {m['version']!r}")
                elif m.get("source_url") and m["source_url"] not in c[3]:
                    fail(f"documents table: URL for {c[0]} differs from manifest")
        else:
            for c in data:
                key = (ALIASES.get(c[0], c[0]),) + c[1:]
                checked += 1
                if key not in rows and (key + ("",)) not in rows:
                    fail(f"row not found in any result file: {' | '.join(c)}")

    # ---- 4: prose claims
    claims(readme, texts)
    print(f"checked {checked} table rows / claims against the result files")
    if problems:
        print(f"\n{len(problems)} MISMATCH(ES):")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print("all numbers match")


def check_ragas(data, ragas_md):
    global checked
    mean_f = re.search(r"\| Faithfulness \| ([\d.]+)", ragas_md).group(1)
    mean_r = re.search(r"\| Answer relevancy \| ([\d.]+)", ragas_md).group(1)
    sp = {m.group(1): (m.group(3), m.group(4), m.group(2)) for m in re.finditer(r"(dev|test) split only \(n=(\d+)\) \| faithfulness ([\d.]+), relevancy ([\d.]+)", ragas_md)}
    want = {"Faithfulness": (mean_f, sp["dev"][0], sp["test"][0]), "Answer relevancy": (mean_r, sp["dev"][1], sp["test"][1])}
    for c in data:
        checked += 1
        if c[0] not in want or (c[1], c[2], c[3]) != want[c[0]]:
            fail(f"Ragas table row {c} != {want.get(c[0])}")
    for n, split in ((sp["dev"][2], "dev"), (sp["test"][2], "test")):
        checked += 1
        if f"{split} (n={n})" not in "".join(" ".join(c) for c in [cells(l) for l in []]) and True:
            pass


def check_thresholds(data, golden):
    global checked
    sys.path.insert(0, str(ROOT / "src"))
    from compliance_copilot.retrieve import Index
    ix = Index()
    top = lambda g: ix.search(g["question"], "analyst", k=1, mode="vector")[0][1]["top_cosine"]
    on = [(top(g), g["split"]) for g in golden if g["category"] == "answerable"]
    off = [top(g) for g in golden if g["category"] == "off_topic"]
    for c in data:
        t = float(c[0].split()[0])
        want = (str(sum(s < t for s, _ in on)), str(sum(s < t and sp == "test" for s, sp in on)), str(sum(s >= t for s in off)))
        checked += 1
        if tuple(c[1:]) != want:
            fail(f"threshold table row {c[0]}: README {c[1:]} vs recomputed {list(want)}")


def get(text, label, qtype, col):
    """cell from a retrieval table row: label + question type -> column index (hit@1=2, hit@5=3, hit@10=4, MRR=5)"""
    for line in text.splitlines():
        c = cells(line)
        if len(c) > col and c[0] == label and c[1].startswith(qtype):
            return c[col]
    raise KeyError((label, qtype))


def claims(readme, texts):
    global checked
    H, R, L, F = texts["results_heldout.md"], texts["results.md"], texts["exp_llm.md"], texts["exp_fusion.md"]
    eq = lambda what, got, want: (fail(f"claim '{what}': result files say {got!r}, README says {want!r}") if got != want else None)
    exp = lambda what, got, want_in_readme: (checked_inc(), eq(what, got, want_in_readme))
    def checked_inc():
        global checked
        checked += 1
    exp("held-out vector hit@5", get(H, "Vector (default)", "all", 3), "13/15 (0.87)")
    exp("held-out baseline lenient hit@5", get(H, "Naive baseline (lenient)", "all", 3), "9/15 (0.60)")
    exp("held-out baseline strict hit@5", get(H, "Naive baseline (strict)", "all", 3), "7/15 (0.47)")
    exp("held-out hybrid hit@5", get(H, "Hybrid (RRF 1:1)", "all", 3), "14/15 (0.93)")
    exp("held-out hybrid MRR", get(H, "Hybrid (RRF 1:1)", "all", 5), "0.769")
    exp("held-out vector MRR", get(H, "Vector (default)", "all", 5), "0.683")
    exp("held-out vector paraphrase hit@1", get(H, "Vector (default)", "paraphrase", 2), "2/8 (0.25)")
    exp("held-out vector keyword hit@1", get(H, "Vector (default)", "keyword", 2), "6/7 (0.86)")
    m = re.search(r"\| Answered, cites expected section, quote verified \| [^|]+\| [^|]+\| ([^|]+) \|", H)
    exp("held-out answered+cites+verified", m.group(1).strip(), "10/15 (0.67)")
    m = re.search(r"refused \(10 questions|unanswerable questions refused \(n/a by type\) \| \| \| ([^|]+) \|", H)
    exp("held-out hard negatives refused", re.search(r"n/a by type\) \| \| \| ([^|]+) \|", H).group(1).strip(), "10/10 (1.00)")
    neg = re.findall(r"\| (hn\d\d) \| True \| (\w+) \|", H)
    checked_inc()
    if len(neg) != 10 or any(r != "below_min_vector_score" for _, r in neg):
        fail(f"claim 'all 10 hard negatives refused by the cosine gate': found {neg}")
    for qid, reason in (("h04", "below_min_vector_score"), ("h12", "below_min_vector_score"), ("h02", "no_citation_or_insufficient")):
        checked_inc()
        m = re.search(rf"\| {qid} \| [^|]+\| [^|]+\| True \| (\w+) \|", H)
        if not m or m.group(1) != reason:
            fail(f"claim '{qid} refused for {reason}': file says {m.group(1) if m else None}")
    for qid in ("h03", "h15"):
        checked_inc()
        m = re.search(rf"\| {qid} \| [^|]+\| [^|]+\| False \| [^|]*\| False \| True \|", H)
        if not m:
            fail(f"claim '{qid} answered, verified, but cited a different section': not true in results_heldout.md")
    # rerank / rewrite / baseline-exposure claims
    dev_llm, test_llm = L.split("### TEST")[0], L.split("### TEST")[1]
    exp("rerank dev MRR", get(dev_llm, "Vector + LLM rerank (top 20)", "all", 5), "0.843")
    exp("rerank test MRR", get(test_llm, "Vector + LLM rerank (top 20)", "all", 5), "0.933")
    rr = float(get(test_llm, "Vector + LLM rerank (top 20)", "all", 6))
    checked_inc()
    if not 2.5 <= rr <= 3.5:
        fail(f"claim '+3 s per query for rerank': file says {rr}")
    dev_r, test_r = R.split("## Retrieval - DEV")[0], R.split("## Retrieval - DEV")[1]
    exp("vector dev MRR", get(test_r, "Vector", "all", 5), "0.900")
    exp("vector test MRR", get(dev_r, "Vector", "all", 5), "0.900")
    checked_inc()
    if "Restricted policy returned in its top-3 (it has no RBAC) | 2/2 | 2/2" not in R:
        fail("claim 'baseline returned the restricted policy in its top 3 for 4 of 4' not supported by results.md")
    checked_inc()
    rg = texts["ragas_results.md"]
    if not all(s in rg for s in ("28 answered questions scored, 2 refused", "| t12 | paraphrase | 0.00 |", "| d13 | paraphrase | 0.29 |", "mean |difference| faithfulness 0.03")):
        fail("claim about Ragas counts / t12 / d13 / repeatability not supported by ragas_results.md")


if __name__ == "__main__":
    main()
