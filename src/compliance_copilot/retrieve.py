"""Hybrid retrieval: BM25 + vector cosine, fused with reciprocal rank fusion (RRF)."""
import json
import re

import numpy as np
from rank_bm25 import BM25Okapi

from . import config
from .embed import embed
from .rbac import filter_indices

_tok = lambda s: re.findall(r"[a-z0-9]+", s.lower())


class Index:
    def __init__(self):
        path = config.INDEX_DIR / "chunks.jsonl"
        self.chunks = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()]
        self.vecs = np.load(config.INDEX_DIR / "vectors.npy")
        self.vecs = self.vecs / np.linalg.norm(self.vecs, axis=1, keepdims=True)
        self.bm25 = BM25Okapi([_tok(c["section"] + " " + c["text"]) for c in self.chunks])

    def search(self, query: str, role: str, k: int = config.TOP_K, mode: str = "hybrid"):
        """Return [(chunk, info)] after RBAC filtering. mode: bm25 | vector | hybrid."""
        ok = np.array(filter_indices(self.chunks, role))
        if len(ok) == 0:
            return []
        bm = self.bm25.get_scores(_tok(query))[ok]
        q = embed([query], kind="query")[0]
        cos = self.vecs[ok] @ (q / np.linalg.norm(q))
        rank_bm = {int(i): r for r, i in enumerate(np.argsort(-bm))}
        rank_vec = {int(i): r for r, i in enumerate(np.argsort(-cos))}
        fused = {}
        for i in range(len(ok)):
            s = 0.0
            if mode in ("bm25", "hybrid") and bm[i] > 0:
                s += 1 / (config.RRF_K + rank_bm[i])
            if mode in ("vector", "hybrid"):
                s += 1 / (config.RRF_K + rank_vec[i])
            fused[i] = s
        top = [i for i in sorted(fused, key=fused.get, reverse=True)[:k] if fused[i] > 0]
        best = float(cos.max())   # best cosine over everything this role may read (mode-independent gate input)
        return [(self.chunks[int(ok[i])],
                 {"rrf": fused[i], "cosine": float(cos[i]), "bm25": float(bm[i]), "top_cosine": best})
                for i in top]
