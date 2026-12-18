"""Optional LLM helpers for retrieval: query rewriting and listwise reranking (local 4B model; both add latency)."""
import json
import re

from .embed import ask_llm

REWRITE_PROMPT = """Rewrite the question as a short keyword search query for Canadian banking compliance guidance
(OSFI Guideline E-23 on model risk management; FINTRAC guidance on compliance programs, risk assessment,
Suspicious Transaction Reports and Large Cash Transaction Reports). Use the formal terms such guidance would use.
Do not answer the question and do not add facts. Output only the query, at most 15 words.

Question: {q}
Query:"""

RERANK_PROMPT = """You rank passages for a search question. Passages come from Canadian compliance guidance.
Question: {q}

Passages:
{passages}

Return the numbers of the {n} passages that best answer the question, most relevant first."""


def rewrite_query(q: str) -> str:
    out = ask_llm(REWRITE_PROMPT.format(q=q), num_predict=48).strip().splitlines()[0:1]
    return re.sub(r"^(query:\s*)", "", out[0].strip(), flags=re.I) if out else ""


def rerank(q: str, cands: list[dict], n: int = 5) -> list[int]:
    """Return candidate indices (0-based) in LLM order; unparseable/duplicate output falls back to the given order."""
    passages = "\n".join(f"[{i + 1}] ({c['section'].split(' > ')[-1][:70]}) {c['text'][:330]}" for i, c in enumerate(cands))
    schema = {"type": "object", "properties": {"ranking": {"type": "array", "items": {"type": "integer"}}}, "required": ["ranking"]}
    try:
        got = json.loads(ask_llm(RERANK_PROMPT.format(q=q, passages=passages, n=n), schema=schema, num_predict=60))["ranking"]
    except Exception:
        return list(range(len(cands)))
    seen, order = set(), []
    for x in got:
        if isinstance(x, int) and 1 <= x <= len(cands) and x - 1 not in seen:
            seen.add(x - 1)
            order.append(x - 1)
    return order + [i for i in range(len(cands)) if i not in seen]
