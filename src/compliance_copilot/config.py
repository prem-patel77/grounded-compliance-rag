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
MIN_VECTOR_SCORE = 0.45   # below this cosine score, refuse instead of answering
