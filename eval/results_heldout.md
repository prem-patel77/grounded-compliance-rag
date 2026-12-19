# Held-out results (one-shot)

Run date: 2026-12-18. 15 answerable questions (5 written during development, 10 written separately from the code and retrieval system: 10 labelled independent, 0 labelled user) and 10 banking-adjacent unanswerable questions. Default system: **Vector**; `MIN_VECTOR_SCORE` = 0.693. Nothing was tuned on this set.

## Retrieval

| System | Questions | hit@1 | hit@5 | hit@10 | MRR | s/query |
|---|---|---|---|---|---|---|
| BM25 | keyword (n=7) | 6/7 (0.86) | 7/7 (1.00) | 7/7 (1.00) | 0.929 |  |
| BM25 | paraphrase (n=8) | 2/8 (0.25) | 6/8 (0.75) | 7/8 (0.88) | 0.423 |  |
| BM25 | all (n=15) | 8/15 (0.53) | 13/15 (0.87) | 14/15 (0.93) | 0.659 | 0.00 |
| Vector **(default)** | keyword (n=7) | 6/7 (0.86) | 7/7 (1.00) | 7/7 (1.00) | 0.929 |  |
| Vector **(default)** | paraphrase (n=8) | 2/8 (0.25) | 6/8 (0.75) | 7/8 (0.88) | 0.469 |  |
| Vector **(default)** | all (n=15) | 8/15 (0.53) | 13/15 (0.87) | 14/15 (0.93) | 0.683 | 0.00 |
| Hybrid (RRF 1:1) | keyword (n=7) | 7/7 (1.00) | 7/7 (1.00) | 7/7 (1.00) | 1.000 |  |
| Hybrid (RRF 1:1) | paraphrase (n=8) | 3/8 (0.38) | 7/8 (0.88) | 8/8 (1.00) | 0.568 |  |
| Hybrid (RRF 1:1) | all (n=15) | 10/15 (0.67) | 14/15 (0.93) | 15/15 (1.00) | 0.769 | 0.00 |
| Naive baseline (strict) | keyword (n=7) | 2/7 (0.29) | 3/7 (0.43) | 4/7 (0.57) | 0.338 |  |
| Naive baseline (strict) | paraphrase (n=8) | 1/8 (0.12) | 4/8 (0.50) | 5/8 (0.62) | 0.275 |  |
| Naive baseline (strict) | all (n=15) | 3/15 (0.20) | 7/15 (0.47) | 9/15 (0.60) | 0.304 |  |
| Naive baseline (lenient) | keyword (n=7) | 4/7 (0.57) | 4/7 (0.57) | 5/7 (0.71) | 0.595 |  |
| Naive baseline (lenient) | paraphrase (n=8) | 3/8 (0.38) | 5/8 (0.62) | 7/8 (0.88) | 0.516 |  |
| Naive baseline (lenient) | all (n=15) | 7/15 (0.47) | 9/15 (0.60) | 12/15 (0.80) | 0.553 |  |

## End-to-end (default system, quote-verified grounding, analyst role)

| Metric | keyword | paraphrase | all |
|---|---|---|---|
| Answered | 7/7 (1.00) | 5/8 (0.62) | 12/15 (0.80) |
| Answered and cites an expected section | 6/7 (0.86) | 4/8 (0.50) | 10/15 (0.67) |
| Answered, cites expected section, quote verified | 6/7 (0.86) | 4/8 (0.50) | 10/15 (0.67) |
| Banking-adjacent unanswerable questions refused (n/a by type) | | | 10/10 (1.00) |
| Mean seconds per answer | | | 3.5 |

## Per-question detail

| id | source | type | refused | reason | cites expected | verified | question |
|---|---|---|---|---|---|---|---|
| h01 | internal | keyword | False |  | True | True | How must a Large Cash Transaction Report be submitted to FINTRAC electronically? |
| h02 | internal | paraphrase | True | no_citation_or_insufficient | False | False | What if we are unable to file reports about suspicious transactions electronically? |
| h03 | internal | keyword | False |  | False | True | What is a compliance program? |
| h04 | internal | paraphrase | True | below_min_vector_score | False | False | Which problem is especially hard to watch for in complex AI models once they are live? |
| h05 | internal | keyword | False |  | True | True | What should the model risk management framework define and reflect? |
| h06 | independent | keyword | False |  | True | True | What does Principle 3.2 of Guideline E-23 say about the data used to develop a model? |
| h07 | independent | keyword | False |  | True | True | How many sections does the Large Cash Transaction Report form have, and what are they? |
| h08 | independent | keyword | False |  | True | True | Which areas of a business should be assessed to identify inherent ML/TF risks? |
| h09 | independent | keyword | False |  | True | True | Do I have to file an Electronic Funds Transfer Report as well as a Large Cash Transaction Report? |
| h10 | independent | paraphrase | False |  | True | True | If a vendor supplies a model to the bank, does the model identification process still apply to it? |
| h11 | independent | paraphrase | False |  | True | True | Whose job is it to make sure model risk gets reported up to the board of directors? |
| h12 | independent | paraphrase | True | below_min_vector_score | False | False | Can I warn my client that I am sending a report about their activity? |
| h13 | independent | paraphrase | False |  | True | True | If an outside firm files our big-cash reports for us, who is responsible if something is wrong? |
| h14 | independent | paraphrase | False |  | True | True | Which employees should get anti-money-laundering training? |
| h15 | independent | paraphrase | False |  | False | True | Does the model risk guideline apply the same way to a small institution and a large one? |

| id | refused | reason | question | answer (first 200 chars) |
|---|---|---|---|---|
| hn01 | True | below_min_vector_score | What is the Bank of Canada's current overnight rate? | I can't answer that from the indexed documents available to your role. |
| hn02 | True | below_min_vector_score | What is the minimum down payment for a home purchase over $500,000? | I can't answer that from the indexed documents available to your role. |
| hn03 | True | below_min_vector_score | How does the CRA tax capital gains on the sale of a rental property? | I can't answer that from the indexed documents available to your role. |
| hn04 | True | below_min_vector_score | What are the Basel III minimum common equity tier 1 requirements? | I can't answer that from the indexed documents available to your role. |
| hn05 | True | below_min_vector_score | What is the maximum cost of borrowing on a payday loan? | I can't answer that from the indexed documents available to your role. |
| hn06 | True | below_min_vector_score | What are the CDIC deposit insurance limits? | I can't answer that from the indexed documents available to your role. |
| hn07 | True | below_min_vector_score | What are a bank's privacy obligations under PIPEDA when sharing customer data? | I can't answer that from the indexed documents available to your role. |
| hn08 | True | below_min_vector_score | What must a mortgage disclosure statement include under FCAC rules? | I can't answer that from the indexed documents available to your role. |
| hn09 | True | below_min_vector_score | Do banks charge GST or HST on safety deposit boxes? | I can't answer that from the indexed documents available to your role. |
| hn10 | True | below_min_vector_score | How is interest on a variable-rate mortgage calculated? | I can't answer that from the indexed documents available to your role. |
