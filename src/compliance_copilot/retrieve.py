"""Retrieval: BM25 + vector cosine, fused (RRF, weighted RRF or normalised-score), optional rewrite + LLM rerank."""
import json
import re
from functools import lru_cache

import numpy as np
from rank_bm25 import BM25Okapi

from . import config
from .embed import embed
from .rbac import filter_indices

_tok = lambda s: re.findall(r"[a-z0-9]+", s.lower())


@lru_cache(maxsize=4096)
def _qvec(text: str) -> tuple:
    v = embed([text], kind="query")[0]
    return tuple(v / np.linalg.norm(v))


class Index:
    def __init__(self):
        path = config.INDEX_DIR / "chunks.jsonl"
        self.chunks = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()]
        self.vecs = np.load(config.INDEX_DIR / "vectors.npy")
        self.vecs = self.vecs / np.linalg.norm(self.vecs, axis=1, keepdims=True)
        self.bm25 = BM25Okapi([_tok(c["section"] + " " + c["text"]) for c in self.chunks])

    def search(self, query: str, role: str, k: int = config.TOP_K, mode: str = "hybrid", *,
               fusion: str = "rrf", w_bm25: float = 1.0, w_vec: float = 1.0,
               rewrite: bool = False, rerank: bool = False, candidates: int = 20):
        """Return [(chunk, info)] after RBAC filtering.

        mode: bm25 | vector | hybrid.  fusion (hybrid only): rrf (weighted by w_*) | norm (min-max scores, weighted).
        rewrite: also search with an LLM-rewritten query.  rerank: LLM reorders the top `candidates`.
        info["top_cosine"] is always the best cosine of the ORIGINAL query over everything the role may read (refusal gate).
        """
        ok = np.array(filter_indices(self.chunks, role))
        if len(ok) == 0:
            return []
        q_orig = np.array(_qvec(query))
        best = float((self.vecs[ok] @ q_orig).max())
        text = query
        if rewrite:
            from .llm_assist import rewrite_query
            rw = rewrite_query(query)
            text = f"{query} {rw}".strip()
        bm = self.bm25.get_scores(_tok(text))[ok]
        cos = self.vecs[ok] @ np.array(_qvec(text))
        n = max(k, candidates) if rerank else k
        rank_bm = {int(i): r for r, i in enumerate(np.argsort(-bm))}
        rank_vec = {int(i): r for r, i in enumerate(np.argsort(-cos))}
        fused = {}
        if mode == "hybrid" and fusion == "norm":
            nb = (bm - bm.min()) / (bm.max() - bm.min() + 1e-9)
            nv = (cos - cos.min()) / (cos.max() - cos.min() + 1e-9)
            fused = {i: w_bm25 * float(nb[i]) + w_vec * float(nv[i]) for i in range(len(ok))}
        else:
            for i in range(len(ok)):
                s = 0.0
                if mode in ("bm25", "hybrid") and bm[i] > 0:
                    s += (w_bm25 if mode == "hybrid" else 1.0) / (config.RRF_K + rank_bm[i])
                if mode in ("vector", "hybrid"):
                    s += (w_vec if mode == "hybrid" else 1.0) / (config.RRF_K + rank_vec[i])
                fused[i] = s
        top = [i for i in sorted(fused, key=fused.get, reverse=True)[:n] if fused[i] > 0]
        if rerank and top:
            from .llm_assist import rerank as llm_rerank
            order = llm_rerank(query, [self.chunks[int(ok[i])] for i in top], n=k)
            top = [top[j] for j in order]
        top = top[:k]
        return [(self.chunks[int(ok[i])],
                 {"rrf": fused[i], "cosine": float(cos[i]), "bm25": float(bm[i]), "top_cosine": best})
                for i in top]
