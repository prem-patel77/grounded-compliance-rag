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
RRF_K = 60
# Refuse when the best cosine over the role's readable chunks is below this. Tuned on the DEV split of
# eval/golden.jsonl only (python eval/run_eval.py --tune): dev answerable top-1 cosine 0.702-0.908, dev off-topic
# 0.533-0.605, any value in [0.605, 0.700] separates them; 0.65 is the midpoint. The margin is narrow (and the
# earlier smoke test saw a banking-adjacent off-topic question at 0.664), so the LLM's INSUFFICIENT_EVIDENCE /
# must-cite check remains a required second line of defence.
MIN_VECTOR_SCORE = 0.65
