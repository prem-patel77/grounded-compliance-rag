# Retrieval experiments

### DEV

| System | Questions | hit@1 | hit@5 | hit@10 | MRR | s/query |
|---|---|---|---|---|---|---|
| Vector + query rewrite | keyword (n=8) | 7/8 (0.88) | 7/8 (0.88) | 8/8 (1.00) | 0.889 |  |
| Vector + query rewrite | paraphrase (n=7) | 4/7 (0.57) | 5/7 (0.71) | 5/7 (0.71) | 0.607 |  |
| Vector + query rewrite | all (n=15) | 11/15 (0.73) | 12/15 (0.80) | 13/15 (0.87) | 0.757 | 4.36 |
| Weighted RRF + query rewrite | keyword (n=8) | 7/8 (0.88) | 7/8 (0.88) | 7/8 (0.88) | 0.875 |  |
| Weighted RRF + query rewrite | paraphrase (n=7) | 3/7 (0.43) | 5/7 (0.71) | 6/7 (0.86) | 0.528 |  |
| Weighted RRF + query rewrite | all (n=15) | 10/15 (0.67) | 12/15 (0.80) | 13/15 (0.87) | 0.713 | 2.41 |
| Vector + LLM rerank (top 20) | keyword (n=8) | 7/8 (0.88) | 7/8 (0.88) | 8/8 (1.00) | 0.893 |  |
| Vector + LLM rerank (top 20) | paraphrase (n=7) | 4/7 (0.57) | 7/7 (1.00) | 7/7 (1.00) | 0.786 |  |
| Vector + LLM rerank (top 20) | all (n=15) | 11/15 (0.73) | 14/15 (0.93) | 15/15 (1.00) | 0.843 | 3.13 |
| Weighted RRF + LLM rerank (top 20) | keyword (n=8) | 7/8 (0.88) | 8/8 (1.00) | 8/8 (1.00) | 0.906 |  |
| Weighted RRF + LLM rerank (top 20) | paraphrase (n=7) | 6/7 (0.86) | 7/7 (1.00) | 7/7 (1.00) | 0.929 |  |
| Weighted RRF + LLM rerank (top 20) | all (n=15) | 13/15 (0.87) | 15/15 (1.00) | 15/15 (1.00) | 0.917 | 3.15 |
| Weighted RRF + rewrite + rerank | keyword (n=8) | 7/8 (0.88) | 8/8 (1.00) | 8/8 (1.00) | 0.917 |  |
| Weighted RRF + rewrite + rerank | paraphrase (n=7) | 5/7 (0.71) | 6/7 (0.86) | 6/7 (0.86) | 0.786 |  |
| Weighted RRF + rewrite + rerank | all (n=15) | 12/15 (0.80) | 14/15 (0.93) | 14/15 (0.93) | 0.856 | 5.90 |

### TEST

| System | Questions | hit@1 | hit@5 | hit@10 | MRR | s/query |
|---|---|---|---|---|---|---|
| Vector + query rewrite | keyword (n=7) | 6/7 (0.86) | 6/7 (0.86) | 7/7 (1.00) | 0.881 |  |
| Vector + query rewrite | paraphrase (n=8) | 5/8 (0.62) | 6/8 (0.75) | 8/8 (1.00) | 0.714 |  |
| Vector + query rewrite | all (n=15) | 11/15 (0.73) | 12/15 (0.80) | 15/15 (1.00) | 0.792 | 4.35 |
| Weighted RRF + query rewrite | keyword (n=7) | 6/7 (0.86) | 6/7 (0.86) | 7/7 (1.00) | 0.875 |  |
| Weighted RRF + query rewrite | paraphrase (n=8) | 4/8 (0.50) | 6/8 (0.75) | 7/8 (0.88) | 0.601 |  |
| Weighted RRF + query rewrite | all (n=15) | 10/15 (0.67) | 12/15 (0.80) | 14/15 (0.93) | 0.729 | 2.28 |
| Vector + LLM rerank (top 20) | keyword (n=7) | 6/7 (0.86) | 7/7 (1.00) | 7/7 (1.00) | 0.929 |  |
| Vector + LLM rerank (top 20) | paraphrase (n=8) | 7/8 (0.88) | 8/8 (1.00) | 8/8 (1.00) | 0.938 |  |
| Vector + LLM rerank (top 20) | all (n=15) | 13/15 (0.87) | 15/15 (1.00) | 15/15 (1.00) | 0.933 | 3.16 |
| Weighted RRF + LLM rerank (top 20) | keyword (n=7) | 6/7 (0.86) | 6/7 (0.86) | 6/7 (0.86) | 0.857 |  |
| Weighted RRF + LLM rerank (top 20) | paraphrase (n=8) | 7/8 (0.88) | 8/8 (1.00) | 8/8 (1.00) | 0.938 |  |
| Weighted RRF + LLM rerank (top 20) | all (n=15) | 13/15 (0.87) | 14/15 (0.93) | 14/15 (0.93) | 0.900 | 3.16 |
| Weighted RRF + rewrite + rerank | keyword (n=7) | 5/7 (0.71) | 7/7 (1.00) | 7/7 (1.00) | 0.857 |  |
| Weighted RRF + rewrite + rerank | paraphrase (n=8) | 5/8 (0.62) | 8/8 (1.00) | 8/8 (1.00) | 0.792 |  |
| Weighted RRF + rewrite + rerank | all (n=15) | 10/15 (0.67) | 15/15 (1.00) | 15/15 (1.00) | 0.822 | 5.47 |
