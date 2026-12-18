# grounded-compliance-rag

Canadian banking compliance copilot.
Local RAG over public Canadian regulatory text (OSFI Guideline E-23, FINTRAC guidance):
- hybrid search (BM25 + Ollama embeddings, fused with reciprocal rank fusion)
- pinpoint citations (document, version, section, page)
- role-based retrieval filtering and PII redaction
- refusal when the evidence is missing

`baseline/rag_baseline.py` is the original single-file prototype, kept as the baseline to measure against.

## Run
1. Put the source files in `data/raw/` and edit `data/raw/manifest.json` (pin each document's version / effective date).
2. `ollama pull nomic-embed-text` and `ollama pull qwen3:4b-instruct`
3. `uv sync`, then `uv run copilot-ingest`, then `uv run copilot --role analyst --mode hybrid`

## Notes
- RBAC is a clearance tag filtered before ranking; the internal document is synthetic. It demonstrates the mechanism, not a deployed control.
- Answers must cite `[S#]` sources; no citation or a low retrieval score gives a refusal.
- `audit.log` stores only PII-redacted queries.

## Roadmap
- [ ] Golden Q&A set with hit rate and MRR (bm25 vs vector vs hybrid)
- [ ] Ragas faithfulness with a stronger judge model
- [ ] Presidio for names and addresses
- [ ] Streamlit / FastAPI UI
