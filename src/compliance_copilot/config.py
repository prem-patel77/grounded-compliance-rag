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
# Refuse when the best cosine over the role's readable chunks is below this. Calibrated on real scores
# (nomic-embed-text with search_query/search_document prefixes): on-topic top-1 cosine 0.705-0.894 (12 questions),
# off-topic 0.487-0.664 (10 questions, incl. banking-adjacent ones). 0.68 sits in the 0.664-0.705 gap; the gap is
# narrow, so the LLM's INSUFFICIENT_EVIDENCE / must-cite check is a required second line of defence.
MIN_VECTOR_SCORE = 0.68
