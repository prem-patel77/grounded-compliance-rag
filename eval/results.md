# Evaluation results

Golden set: `eval/golden.jsonl` (30 answerable, 8 off-topic, 4 role-restricted). `MIN_VECTOR_SCORE` = 0.65 (tuned on dev only). Retrieval is scored as the `analyst` role; a hit is any retrieved chunk under an expected section (same document, section-path prefix). Naive baseline = `baseline/rag_baseline.py` recipe (blank-line chunks, embeddings only, no metadata, no RBAC) over 4691 chunks; its hit means the retrieved paragraph either contains >=60% of an expected chunk's 6-word shingles or lies >=80% inside the expected section's text (so small paragraphs are not penalised for being smaller than our chunks).

## Retrieval - TEST split (headline numbers)

| System | Questions | n | hit@1 | hit@5 | hit@10 | MRR |
|---|---|---|---|---|---|---|
| BM25 | keyword | 7 | 0.71 | 0.86 | 1.00 | 0.804 |
| BM25 | paraphrase | 8 | 0.38 | 0.62 | 0.75 | 0.457 |
| BM25 | all | 15 | 0.53 | 0.73 | 0.87 | 0.619 |
| Vector | keyword | 7 | 0.86 | 1.00 | 1.00 | 0.929 |
| Vector | paraphrase | 8 | 0.75 | 1.00 | 1.00 | 0.875 |
| Vector | all | 15 | 0.80 | 1.00 | 1.00 | 0.900 |
| Hybrid (RRF) | keyword | 7 | 0.86 | 0.86 | 1.00 | 0.875 |
| Hybrid (RRF) | paraphrase | 8 | 0.50 | 0.75 | 0.75 | 0.625 |
| Hybrid (RRF) | all | 15 | 0.67 | 0.80 | 0.87 | 0.742 |
| Naive baseline | keyword | 7 | 0.29 | 0.71 | 1.00 | 0.445 |
| Naive baseline | paraphrase | 8 | 0.38 | 0.62 | 0.75 | 0.516 |
| Naive baseline | all | 15 | 0.33 | 0.67 | 0.87 | 0.483 |

## Retrieval - DEV split (used for tuning; shown separately)

| System | Questions | n | hit@1 | hit@5 | hit@10 | MRR |
|---|---|---|---|---|---|---|
| BM25 | keyword | 8 | 0.88 | 1.00 | 1.00 | 0.906 |
| BM25 | paraphrase | 7 | 0.43 | 0.57 | 0.86 | 0.532 |
| BM25 | all | 15 | 0.67 | 0.80 | 0.93 | 0.732 |
| Vector | keyword | 8 | 1.00 | 1.00 | 1.00 | 1.000 |
| Vector | paraphrase | 7 | 0.71 | 0.86 | 0.86 | 0.786 |
| Vector | all | 15 | 0.87 | 0.93 | 0.93 | 0.900 |
| Hybrid (RRF) | keyword | 8 | 0.88 | 1.00 | 1.00 | 0.917 |
| Hybrid (RRF) | paraphrase | 7 | 0.57 | 1.00 | 1.00 | 0.714 |
| Hybrid (RRF) | all | 15 | 0.73 | 1.00 | 1.00 | 0.822 |
| Naive baseline | keyword | 8 | 0.62 | 1.00 | 1.00 | 0.771 |
| Naive baseline | paraphrase | 7 | 0.43 | 0.57 | 0.71 | 0.514 |
| Naive baseline | all | 15 | 0.53 | 0.80 | 0.87 | 0.651 |

## Refusal and role restriction (end-to-end, LLM in the loop)

| Check | dev | test |
|---|---|---|
| Off-topic refused (BM25) | 4/4 | 4/4 |
| Off-topic refused (Vector) | 4/4 | 4/4 |
| Off-topic refused (Hybrid (RRF)) | 4/4 | 4/4 |
| Off-topic: naive baseline says "I don't know" | 4/4 | 4/4 |
| Restricted Q refused for customer-service (BM25) | 2/2 | 2/2 |
| Restricted Q refused for analyst (BM25) | 2/2 | 2/2 |
| Restricted Q refused for customer-service (Vector) | 2/2 | 2/2 |
| Restricted Q refused for analyst (Vector) | 2/2 | 2/2 |
| Restricted Q refused for customer-service (Hybrid (RRF)) | 2/2 | 2/2 |
| Restricted Q refused for analyst (Hybrid (RRF)) | 2/2 | 2/2 |
| Restricted Q answered with correct citation for compliance-officer (BM25) | 2/2 | 2/2 |
| Restricted Q answered with correct citation for compliance-officer (Vector) | 2/2 | 2/2 |
| Restricted Q answered with correct citation for compliance-officer (Hybrid (RRF)) | 2/2 | 2/2 |
| Restricted text present in non-compliance contexts (all runs) | 0 | 0 (total over both splits) |
| Naive baseline returns the restricted policy in its top-3 (no RBAC) | 2/2 | 2/2 |

## End-to-end answers on answerable questions (hybrid, analyst)

| Split | Type | Answered (not refused) | Cites an expected section |
|---|---|---|---|
| dev | keyword | 8/8 | 8/8 |
| dev | paraphrase | 7/7 | 7/7 |
| dev | all | 15/15 | 15/15 |
| test | keyword | 6/7 | 6/7 |
| test | paraphrase | 7/8 | 5/8 |
| test | all | 13/15 | 11/15 |

'Cites an expected section' only checks that a cited chunk is in the right place; it does not judge whether the answer text is faithful (see Ragas, Step 6).

## Hybrid misses (not in top 5)

| id | split | type | rank | question |
|---|---|---|---|---|
| t01 | test | keyword | 8 | What is the definition of a Model in Guideline E-23? |
| t09 | test | paraphrase | >10 | What should I do when a client I already reported keeps making questionable transactions? |
| t14 | test | paraphrase | >10 | When do several smaller cash deposits have to be added together into one reportable event? |
