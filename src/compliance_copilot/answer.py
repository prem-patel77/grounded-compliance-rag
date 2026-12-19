"""Grounded answering with source citations, quote verification and a refusal path."""
import json
import logging
import re

from . import config
from .embed import ask_llm
from .ingest import clean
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

QUOTE_PROMPT = """You are a compliance assistant for a Canadian bank. Answer ONLY from the numbered sources below.
Reply as JSON with two fields:
- "answer": a short answer in your own words; put the source id in square brackets after each claim, e.g. [S2].
- "citations": one entry per source you used, each with "source" (e.g. "S2") and "quote": an EXACT, word-for-word
  excerpt copied from that source (10 to 30 words, no source tags like [S2] inside it) that supports the claim. Never paraphrase inside a quote.
If the sources do not contain the answer, return {{"answer": "INSUFFICIENT_EVIDENCE", "citations": []}}.

Sources:
{sources}

Question: {question}"""

QUOTE_SCHEMA = {"type": "object", "required": ["answer", "citations"], "properties": {
    "answer": {"type": "string", "maxLength": 700},
    "citations": {"type": "array", "maxItems": 3, "items": {"type": "object", "required": ["source", "quote"],
                  "properties": {"source": {"type": "string"}, "quote": {"type": "string", "maxLength": 300}}}}}}

MIN_QUOTE_CHARS = 25      # a verified quote must contain at least this many verbatim characters
MIN_VERBATIM_SHARE = 0.7  # ... and at least this share of what the model wrote, measured from the start of the quote


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9$%]+", " ", clean(s).lower()).strip()


def verify_quote(quote: str, chunk_text: str) -> str | None:
    """Return the verbatim part of the model's quote if it is found in the chunk, else None.

    Comparison ignores case, spacing, punctuation and a copied source tag like "[S3]". The quote has to START verbatim:
    the longest prefix found in the chunk must be >= MIN_QUOTE_CHARS and >= MIN_VERBATIM_SHARE of the quote (the 4B model
    often copies a passage correctly and then drifts at the end; only the verbatim prefix is kept and shown).
    Text after an elision ("...") is ignored."""
    quote = re.sub(r"\\[nrt]", " ", quote)   # post-held-out fix: the model pads quotes with literal "\n" / "\r" / "\t" sequences
    q = _norm(re.split(r"\.{3,}|\u2026", re.sub(r"\s*\[S\d+\]", "", quote))[0])
    body = _norm(chunk_text)
    if len(q) < MIN_QUOTE_CHARS:
        return None
    lo, hi = 0, len(q)
    while lo < hi:                       # longest prefix of q that occurs in body (monotone, so bisect)
        mid = (lo + hi + 1) // 2
        lo, hi = (mid, hi) if q[:mid] in body else (lo, mid - 1)
    if lo < MIN_QUOTE_CHARS or lo < MIN_VERBATIM_SHARE * len(q):
        return None
    return q[:lo]


def _legacy(clean_q, hits):
    sources = "\n\n".join(f"[S{n}] ({c['citation']})\n{c['text']}" for n, (c, _) in enumerate(hits, 1))
    text = ask_llm(PROMPT.format(sources=sources, question=clean_q)).strip()
    used = sorted({int(n) for n in re.findall(r"\[S(\d+)\]", text) if 0 < int(n) <= len(hits)})
    if "INSUFFICIENT_EVIDENCE" in text or not used:   # no citation = not grounded
        return None, "no_citation_or_insufficient"
    return {"answer": text, "refused": False, "quotes_verified": None,
            "citations": [{"id": f"S{n}", "chunk_id": hits[n - 1][0]["chunk_id"], "citation": hits[n - 1][0]["citation"]} for n in used]}, None


def _quoted(clean_q, hits):
    sources = "\n\n".join(f"[S{n}] ({c['citation']})\n{c['text']}" for n, (c, _) in enumerate(hits, 1))
    try:
        raw = ask_llm(QUOTE_PROMPT.format(sources=sources, question=clean_q), schema=QUOTE_SCHEMA, num_predict=600)
    except Exception:    # timeout / server error: fail closed
        return None, "llm_error"
    try:
        out = json.loads(raw)
        text, cites = str(out["answer"]).strip(), out["citations"]
    except Exception:
        return None, "unparseable"
    if "INSUFFICIENT_EVIDENCE" in text or not cites:
        return None, "no_citation_or_insufficient"
    verified = []
    for c in cites:
        m = re.fullmatch(r"\[?S(\d+)\]?", str(c.get("source", "")).strip())
        n = int(m.group(1)) if m else 0
        if not (0 < n <= len(hits)) or (verified_quote := verify_quote(str(c.get("quote", "")), hits[n - 1][0]["text"])) is None:
            return None, "quote_not_in_chunk"
        verified.append((n, str(c["quote"]).strip(), verified_quote))
    marked = {int(n) for n in re.findall(r"\[S(\d+)\]", text)}
    if not marked or not marked <= {n for n, _, _ in verified}:   # every cited [S#] in the answer needs a verified quote
        return None, "claim_without_verified_quote"
    return {"answer": text, "refused": False, "quotes_verified": True,
            "citations": [{"id": f"S{n}", "chunk_id": hits[n - 1][0]["chunk_id"], "citation": hits[n - 1][0]["citation"],
                           "quote": q, "verified_text": v} for n, q, v in verified]}, None


def answer(index: Index, question: str, role: str, mode: str = config.DEFAULT_MODE, grounding: str = "quote", **search_opts) -> dict:
    clean_q, pii = scrub(question)
    # redaction placeholders like [SIN] are noise (and match BM25 tokens), so search without them
    hits = index.search(re.sub(r"\[[A-Z]+\]", " ", clean_q), role, mode=mode, **search_opts)
    best_cos = max((h[1]["top_cosine"] for h in hits), default=0.0)
    reason = None
    if not hits or best_cos < config.MIN_VECTOR_SCORE:
        result, reason = None, "below_min_vector_score"
    else:
        result, reason = (_quoted if grounding == "quote" else _legacy)(clean_q, hits)
    if result is None:
        result = {"answer": REFUSAL, "citations": [], "refused": True, "quotes_verified": None}
    result["refusal_reason"] = reason
    # audit log: redacted question only, never raw PII
    log.info(json.dumps({"role": role, "question": clean_q, "pii_found": pii, "refused": result["refused"], "reason": reason,
                         "chunks": [c["chunk_id"] for c, _ in hits]}))
    result["contexts"] = [c["text"] for c, _ in hits]
    return result
