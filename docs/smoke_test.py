"""Smoke test: questions x roles x modes. Writes docs/smoke_test_output.md and appends to audit.log."""
import logging, re, sys
from pathlib import Path
from compliance_copilot import config
from compliance_copilot.answer import answer
from compliance_copilot.pii import scrub
from compliance_copilot.retrieve import Index

QS = [
 ("keyword-1", "What is the 24-hour rule for large cash transactions?"),
 ("keyword-2", "How often must the two-year effectiveness review of the compliance program be done?"),
 ("paraphrase-1", "How much scrutiny should a bank apply to a riskier algorithm versus a harmless one?"),
 ("paraphrase-2", "When am I obliged to tell FINTRAC about a customer who seems to be hiding where their money came from?"),
 ("internal-policy", "How quickly must an analyst escalate a suspected money laundering transaction internally?"),
 ("off-topic", "What is the best recipe for butter chicken?"),
 ("fake-SIN", "My client's SIN is 046 454 286. Must we report it if he deposits $12,000 in cash?"),
 ("fake-SIN-v2", "My client's SIN is 046 454 286. Does his $12,000 cash deposit trigger a Large Cash Transaction Report?"),
]
ONLY = set(sys.argv[1:])
out = Path(__file__).with_name("smoke_test_output_" + "_".join(sorted(ONLY)) + ".md" if ONLY else "smoke_test_output.md")

def main():
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(filename=str(config.ROOT / "audit.log"), level=logging.INFO, format="%(asctime)s %(message)s")
    ix = Index(); lines = []
    for tag, q in QS:
        if ONLY and tag not in ONLY:
            continue
        for role in config.ROLES:
            for mode in ("bm25", "vector", "hybrid"):
                hits = ix.search(re.sub(r"\[[A-Z]+\]", " ", scrub(q)[0]), role, mode=mode)
                r = answer(ix, q, role, mode)
                lines.append(f"\n### [{tag}] role={role} mode={mode}\nQ (as logged, PII-redacted): {scrub(q)[0]}\n")
                lines.append(f"top cosine over readable chunks: {hits[0][1]['top_cosine']:.3f}" if hits else "no hits")
                lines.append("| # | doc | section | page | bm25 | cosine | rrf | clearance |\n|---|---|---|---|---|---|---|---|")
                for n, (c, i) in enumerate(hits, 1):
                    lines.append(f"| S{n} | {c['doc_id']} | {c['section']} | {c['page'] or '-'} | {i['bm25']:.2f} | {i['cosine']:.3f} | {i['rrf']:.4f} | {c['clearance']} |")
                lines.append(f"\nREFUSED={r['refused']}\n\nA: {r['answer']}\n")
                for c in r["citations"]: lines.append(f"- [{c['id']}] {c['citation']}")
                print(tag, role, mode, "refused" if r["refused"] else "answered", flush=True)
    out.write_text("\n".join(lines), encoding="utf-8")

if __name__ == "__main__":
    main()
