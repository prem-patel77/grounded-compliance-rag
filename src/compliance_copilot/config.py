from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"          # put PDFs / HTML / MD here
INDEX_DIR = ROOT / "data" / "index"      # chunks.jsonl + vectors.npy are written here
MANIFEST = RAW_DIR / "manifest.json"     # per-document metadata (title, version, clearance)

OLLAMA = "http://localhost:11434"
EMBED_MODEL = "nomic-embed-text"
CHAT_MODEL = "qwen3:4b-instruct"

# Clearance ladder: a role can read its own level and everything below it.
CLEARANCE = {"public": 0, "internal": 1, "compliance-only": 2}
ROLES = {"customer-service": 0, "analyst": 1, "compliance-officer": 2}

TOP_K = 5
# Default retrieval mode, chosen from the Step 5 / 5b dev+test results (eval/results.md, eval/exp_*.md): plain vector search
# had the best or tied-best MRR on test and was not beaten consistently by any fusion, rerank or rewrite variant.
DEFAULT_MODE = "vector"
RRF_K = 60
# Refuse when the best cosine over the role's readable chunks is below this. Tuned on the DEV split of
# eval/golden.jsonl only (python eval/run_eval.py --tune). Dev now includes 6 banking-adjacent hard negatives:
# dev answerable top-1 cosine 0.702-0.908, dev off-topic/hard negatives 0.533-0.684; any value in [0.685, 0.700]
# separates them and 0.693 is the midpoint. The gap is only ~0.02 wide: the cosine gate cannot be the only defence
# (answerable questions near the bottom of the range will be falsely refused, hard negatives near the top slip through
# to the LLM's INSUFFICIENT_EVIDENCE / quote check).
MIN_VECTOR_SCORE = 0.693
