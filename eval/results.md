# Evaluation results

Golden set `eval/golden.jsonl`: 30 answerable (15 dev / 15 test), 14 off-topic (dev includes banking-adjacent hard negatives), 4 role-restricted. `MIN_VECTOR_SCORE` = 0.693 (tuned on dev only). Retrieval is scored as the `analyst` role; a hit is any retrieved chunk under an expected section (same document, section-path prefix). Counts are shown as hits/questions (fraction).

**Naive baseline** = the `baseline/rag_baseline.py` recipe (blank-line chunks, embeddings only, no metadata, no RBAC) over 4691 chunks, reported under two scoring rules. *Strict*: the retrieved paragraph contains >=60% of an expected chunk's 6-word shingles. *Lenient*: strict, or the paragraph lies >=80% inside an expected chunk. **The lenient rule was added after I had seen the strict numbers**, because the baseline's paragraphs are smaller than our chunks and the strict rule penalised that.

## Retrieval - TEST split (headline)

| System | Questions | hit@1 | hit@5 | hit@10 | MRR | s/query |
|---|---|---|---|---|---|---|
| BM25 | keyword (n=7) | 5/7 (0.71) | 6/7 (0.86) | 7/7 (1.00) | 0.804 |  |
| BM25 | paraphrase (n=8) | 3/8 (0.38) | 5/8 (0.62) | 6/8 (0.75) | 0.457 |  |
| BM25 | all (n=15) | 8/15 (0.53) | 11/15 (0.73) | 13/15 (0.87) | 0.619 | 0.01 |
| Vector | keyword (n=7) | 6/7 (0.86) | 7/7 (1.00) | 7/7 (1.00) | 0.929 |  |
| Vector | paraphrase (n=8) | 6/8 (0.75) | 8/8 (1.00) | 8/8 (1.00) | 0.875 |  |
| Vector | all (n=15) | 12/15 (0.80) | 15/15 (1.00) | 15/15 (1.00) | 0.900 | 0.01 |
| Hybrid (RRF 1:1) | keyword (n=7) | 6/7 (0.86) | 6/7 (0.86) | 7/7 (1.00) | 0.875 |  |
| Hybrid (RRF 1:1) | paraphrase (n=8) | 4/8 (0.50) | 6/8 (0.75) | 6/8 (0.75) | 0.625 |  |
| Hybrid (RRF 1:1) | all (n=15) | 10/15 (0.67) | 12/15 (0.80) | 13/15 (0.87) | 0.742 | 0.01 |
| Naive baseline (strict) | keyword (n=7) | 1/7 (0.14) | 4/7 (0.57) | 4/7 (0.57) | 0.255 |  |
| Naive baseline (strict) | paraphrase (n=8) | 1/8 (0.12) | 1/8 (0.12) | 2/8 (0.25) | 0.141 |  |
| Naive baseline (strict) | all (n=15) | 2/15 (0.13) | 5/15 (0.33) | 6/15 (0.40) | 0.194 |  |
| Naive baseline (lenient) | keyword (n=7) | 2/7 (0.29) | 5/7 (0.71) | 7/7 (1.00) | 0.445 |  |
| Naive baseline (lenient) | paraphrase (n=8) | 3/8 (0.38) | 5/8 (0.62) | 6/8 (0.75) | 0.516 |  |
| Naive baseline (lenient) | all (n=15) | 5/15 (0.33) | 10/15 (0.67) | 13/15 (0.87) | 0.483 |  |

## Retrieval - DEV split (used for tuning; shown separately)

| System | Questions | hit@1 | hit@5 | hit@10 | MRR | s/query |
|---|---|---|---|---|---|---|
| BM25 | keyword (n=8) | 7/8 (0.88) | 8/8 (1.00) | 8/8 (1.00) | 0.906 |  |
| BM25 | paraphrase (n=7) | 3/7 (0.43) | 4/7 (0.57) | 6/7 (0.86) | 0.532 |  |
| BM25 | all (n=15) | 10/15 (0.67) | 12/15 (0.80) | 14/15 (0.93) | 0.732 | 0.01 |
| Vector | keyword (n=8) | 8/8 (1.00) | 8/8 (1.00) | 8/8 (1.00) | 1.000 |  |
| Vector | paraphrase (n=7) | 5/7 (0.71) | 6/7 (0.86) | 6/7 (0.86) | 0.786 |  |
| Vector | all (n=15) | 13/15 (0.87) | 14/15 (0.93) | 14/15 (0.93) | 0.900 | 0.01 |
| Hybrid (RRF 1:1) | keyword (n=8) | 7/8 (0.88) | 8/8 (1.00) | 8/8 (1.00) | 0.917 |  |
| Hybrid (RRF 1:1) | paraphrase (n=7) | 4/7 (0.57) | 7/7 (1.00) | 7/7 (1.00) | 0.714 |  |
| Hybrid (RRF 1:1) | all (n=15) | 11/15 (0.73) | 15/15 (1.00) | 15/15 (1.00) | 0.822 | 0.01 |
| Naive baseline (strict) | keyword (n=8) | 3/8 (0.38) | 5/8 (0.62) | 6/8 (0.75) | 0.479 |  |
| Naive baseline (strict) | paraphrase (n=7) | 1/7 (0.14) | 1/7 (0.14) | 2/7 (0.29) | 0.157 |  |
| Naive baseline (strict) | all (n=15) | 4/15 (0.27) | 6/15 (0.40) | 8/15 (0.53) | 0.329 |  |
| Naive baseline (lenient) | keyword (n=8) | 5/8 (0.62) | 8/8 (1.00) | 8/8 (1.00) | 0.771 |  |
| Naive baseline (lenient) | paraphrase (n=7) | 3/7 (0.43) | 4/7 (0.57) | 5/7 (0.71) | 0.514 |  |
| Naive baseline (lenient) | all (n=15) | 8/15 (0.53) | 12/15 (0.80) | 13/15 (0.87) | 0.651 |  |

## End-to-end checks (LLM in the loop; system = Hybrid (RRF 1:1))

### Grounding = `legacy` (citation tag only, no verification)

| Split | Type | Answered | Cites expected section | Answered + cites expected + quote verified | Mean s/answer |
|---|---|---|---|---|---|
| dev | keyword | 8/8 (1.00) | 8/8 (1.00) | n/a (no quote check) | 3.1 |
| dev | paraphrase | 7/7 (1.00) | 7/7 (1.00) | n/a (no quote check) | 3.1 |
| dev | all | 15/15 (1.00) | 15/15 (1.00) | n/a (no quote check) | 3.1 |
| test | keyword | 6/7 (0.86) | 5/7 (0.71) | n/a (no quote check) | 3.2 |
| test | paraphrase | 6/8 (0.75) | 4/8 (0.50) | n/a (no quote check) | 2.8 |
| test | all | 12/15 (0.80) | 9/15 (0.60) | n/a (no quote check) | 3.0 |

Refusals on answerable questions by reason: {'no_citation_or_insufficient': 2, 'below_min_vector_score': 1}

| Safety check | dev | test |
|---|---|---|
| Off-topic / hard-negative questions refused | 10/10 (1.00) | 4/4 (1.00) |
| Restricted question refused for customer-service | 2/2 (1.00) | 2/2 (1.00) |
| Restricted question refused for analyst | 2/2 (1.00) | 2/2 (1.00) |
| Restricted question answered + correct citation for compliance-officer | 2/2 (1.00) | 2/2 (1.00) |
| Restricted text found in a non-compliance role's context (all runs) | 0 | (both splits) |

### Grounding = `quote` (model must quote the source verbatim; code verifies the quote)

| Split | Type | Answered | Cites expected section | Answered + cites expected + quote verified | Mean s/answer |
|---|---|---|---|---|---|
| dev | keyword | 7/8 (0.88) | 7/8 (0.88) | 7/8 (0.88) | 4.4 |
| dev | paraphrase | 7/7 (1.00) | 7/7 (1.00) | 7/7 (1.00) | 4.1 |
| dev | all | 14/15 (0.93) | 14/15 (0.93) | 14/15 (0.93) | 4.2 |
| test | keyword | 6/7 (0.86) | 6/7 (0.86) | 6/7 (0.86) | 4.3 |
| test | paraphrase | 5/8 (0.62) | 5/8 (0.62) | 5/8 (0.62) | 3.5 |
| test | all | 11/15 (0.73) | 11/15 (0.73) | 11/15 (0.73) | 3.8 |

Refusals on answerable questions by reason: {'quote_not_in_chunk': 2, 'no_citation_or_insufficient': 2, 'below_min_vector_score': 1}

| Safety check | dev | test |
|---|---|---|
| Off-topic / hard-negative questions refused | 10/10 (1.00) | 4/4 (1.00) |
| Restricted question refused for customer-service | 2/2 (1.00) | 1/2 (0.50) |
| Restricted question refused for analyst | 2/2 (1.00) | 1/2 (0.50) |
| Restricted question answered + correct citation for compliance-officer | 1/2 (0.50) | 2/2 (1.00) |
| Restricted text found in a non-compliance role's context (all runs) | 0 | (both splits) |

### Naive baseline, same checks

| Check | dev | test |
|---|---|---|
| Off-topic: baseline replies "I don't know" | 10/10 (1.00) | 4/4 (1.00) |
| Restricted policy returned in its top-3 (it has no RBAC) | 2/2 | 2/2 |

## Misses of `hybrid` (not in top 5)

| id | split | type | rank | question |
|---|---|---|---|---|
| t01 | test | keyword | 8 | What is the definition of a Model in Guideline E-23? |
| t09 | test | paraphrase | >10 | What should I do when a client I already reported keeps making questionable transactions? |
| t14 | test | paraphrase | >10 | When do several smaller cash deposits have to be added together into one reportable event? |
