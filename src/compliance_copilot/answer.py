"""Grounded answering with chunk-ID citations and a refusal path."""
import json
import logging
import re

from . import config
from .embed import ask_llm
from .pii import scrub
from .retrieve import Index

log = logging.getLogger("audit")

REFUSAL = "I can't answer that from the indexed documents available to your role."

PROMPT = """You are a compliance assistant for a Canadian bank. Answer ONLY from the numbered
sources below. After every claim, cite the source id in square brackets, e.g. [S2].
If the sources do not contain the answer, reply exactly: INSUFFICIENT_EVIDENCE

Sources:
{sources}

Question: {question}
Answer:"""


def answer(index: Index, question: str, role: str, mode: str = "hybrid") -> dict:
    clean_q, pii = scrub(question)
    # redaction placeholders like [SIN] are noise (and match BM25 tokens), so search without them
    hits = index.search(re.sub(r"\[[A-Z]+\]", " ", clean_q), role, mode=mode)
    best_cos = max((h[1]["top_cosine"] for h in hits), default=0.0)
    if not hits or best_cos < config.MIN_VECTOR_SCORE:
        result = {"answer": REFUSAL, "citations": [], "refused": True}
    else:
        sources = "\n\n".join(f"[S{n}] ({c['citation']})\n{c['text']}" for n, (c, _) in enumerate(hits, 1))
        text = ask_llm(PROMPT.format(sources=sources, question=clean_q)).strip()
        used = sorted({int(n) for n in re.findall(r"\[S(\d+)\]", text) if 0 < int(n) <= len(hits)})
        if "INSUFFICIENT_EVIDENCE" in text or not used:   # no citation = not grounded
            result = {"answer": REFUSAL, "citations": [], "refused": True}
        else:
            result = {"answer": text, "refused": False,
                      "citations": [{"id": f"S{n}", "chunk_id": hits[n - 1][0]["chunk_id"],
                                     "citation": hits[n - 1][0]["citation"]} for n in used]}
    # audit log: redacted question only, never raw PII
    log.info(json.dumps({"role": role, "question": clean_q, "pii_found": pii,
                         "refused": result["refused"],
                         "chunks": [c["chunk_id"] for c, _ in hits]}))
    result["contexts"] = [c["text"] for c, _ in hits]
    return result
