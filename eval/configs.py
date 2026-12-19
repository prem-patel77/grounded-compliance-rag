"""Named retrieval systems. Keys are passed to Index.search(mode=..., **rest). Add new systems here."""
CONFIGS = {
    "bm25": dict(mode="bm25"),
    "vector": dict(mode="vector"),
    "hybrid": dict(mode="hybrid"),   # equal-weight RRF: the Step 5 default
    # 5b-b fusion variants; weights chosen on DEV only (eval/experiments.py --grid fusion)
    "hybrid-wrrf": dict(mode="hybrid", fusion="rrf", w_bm25=0.25, w_vec=1.0),
    "hybrid-norm": dict(mode="hybrid", fusion="norm", w_bm25=1.0, w_vec=1.0),
    # 5b-c: LLM-assisted retrieval (local 4B model per query; latency reported)
    "vector+rerank": dict(mode="vector", rerank=True, candidates=20),
    "wrrf+rerank": dict(mode="hybrid", fusion="rrf", w_bm25=0.25, w_vec=1.0, rerank=True, candidates=20),
    "vector+rewrite": dict(mode="vector", rewrite=True),
    "wrrf+rewrite": dict(mode="hybrid", fusion="rrf", w_bm25=0.25, w_vec=1.0, rewrite=True),
    "wrrf+rewrite+rerank": dict(mode="hybrid", fusion="rrf", w_bm25=0.25, w_vec=1.0, rewrite=True, rerank=True, candidates=20),
}
NAMES = {"vector+rerank": "Vector + LLM rerank (top 20)", "wrrf+rerank": "Weighted RRF + LLM rerank (top 20)", "vector+rewrite": "Vector + query rewrite", "wrrf+rewrite": "Weighted RRF + query rewrite", "wrrf+rewrite+rerank": "Weighted RRF + rewrite + rerank",
         "bm25": "BM25", "vector": "Vector", "hybrid": "Hybrid (RRF 1:1)", "hybrid-wrrf": "Hybrid weighted RRF (bm25 x0.25)", "hybrid-norm": "Hybrid normalised-score (1:1)",
         "baseline_strict": "Naive baseline (strict)", "baseline_lenient": "Naive baseline (lenient)"}

# The system used by the CLI/answer path and by eval/run_heldout.py. Chosen from DEV/TEST results at the end of Step 5b.
DEFAULT_SYSTEM = "vector"
