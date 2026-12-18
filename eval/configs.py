"""Named retrieval systems. Keys are passed to Index.search(mode=..., **rest). Add new systems here."""
CONFIGS = {
    "bm25": dict(mode="bm25"),
    "vector": dict(mode="vector"),
    "hybrid": dict(mode="hybrid"),   # equal-weight RRF: the Step 5 default
    # 5b-b fusion variants; weights chosen on DEV only (eval/experiments.py --grid fusion)
    "hybrid-wrrf": dict(mode="hybrid", fusion="rrf", w_bm25=0.25, w_vec=1.0),
    "hybrid-norm": dict(mode="hybrid", fusion="norm", w_bm25=1.0, w_vec=1.0),
}
NAMES = {"bm25": "BM25", "vector": "Vector", "hybrid": "Hybrid (RRF 1:1)", "hybrid-wrrf": "Hybrid weighted RRF (bm25 x0.25)", "hybrid-norm": "Hybrid normalised-score (1:1)",
         "baseline_strict": "Naive baseline (strict)", "baseline_lenient": "Naive baseline (lenient)"}
