# Grounded Compliance RAG

A local RAG demo for **Canadian banking compliance questions**. It answers only from a small set of public documents: OSFI Guideline E-23 on model risk management and four FINTRAC guidance pages. Every answer cites the section and page it came from. The code checks that the quoted evidence really appears in that passage, and the system refuses when it can't back an answer up. Restricted documents are hidden from roles that shouldn't read them, and personal data is redacted from queries and logs. It all runs on one machine with Ollama (`nomic-embed-text` for embeddings, `qwen3:4b-instruct` for answers).

> **This is a learning and portfolio project, not legal or compliance advice.** I don't claim it never hallucinates. See [Limitations](#limitations).

> ### Key findings
> - **What it does:** answers Canadian AML and model-risk questions from OSFI E-23 and four FINTRAC guidance pages. It cites the section and page, verifies a quoted passage, refuses when it can't ground an answer, and hides restricted documents from roles that shouldn't read them. It runs fully locally.
> - **Retrieval (held-out, 15 questions, run once):** vector search put an expected section in the top 5 for **13/15** questions. The naive blank-line baseline got **9/15** (lenient scoring) and **7/15** (strict).
> - **Refusal:** **10/10** banking-adjacent questions the documents can't answer were refused.
> - **End to end:** **10/15** answerable held-out questions were answered with the expected section cited and the quote verified.
> - **Main weakness:** paraphrased questions are much harder than questions that reuse the documents' wording (vector hit@1 **2/8** on paraphrases vs 6/7 on keyword questions).
> - **Caveat:** plain hybrid search scored a little higher than the vector default on the held-out set (hit@5 14/15 vs 13/15), but with only 15 questions that difference is **within noise**.

## Architecture

```mermaid
flowchart LR
    RAW["data/raw/*<br/>PDF, HTML, MD<br/>+ manifest.json"] --> ING["ingest<br/>section-aware chunks<br/>(page + section path)"]
    ING --> IDX[("index<br/>chunks.jsonl<br/>vectors.npy")]
    Q["question + role"] --> PII["PII redaction<br/>(SIN, card, email, phone)"]
    PII --> RET["retrieve<br/>vector (default) / BM25 / hybrid"]
    IDX --> RBAC["role filter<br/>clearance applied BEFORE ranking"]
    RBAC --> RET
    RET --> GATE{"cosine gate<br/>MIN_VECTOR_SCORE"}
    GATE -- "below" --> REF["refuse"]
    GATE --> LLM["LLM answer as JSON:<br/>text + verbatim quote per source"]
    LLM --> CHK{"quote check<br/>quote must be in the cited chunk"}
    CHK -- "fail" --> REF
    CHK --> ANS["answer + citations<br/>doc, section, page"]
    PII --> LOG[("audit.log<br/>redacted question,<br/>role, chunk ids")]
    ANS --> LOG
    REF --> LOG
```

1. **Ingest** ([ingest.py](src/compliance_copilot/ingest.py)): PDF, HTML and Markdown files are split into chunks of at most about 1,400 characters. Each chunk gets a section path (for example `D. Model lifecycle management > D.2 Components of the model lifecycle > Model decommission`) and, for PDFs, a page number. Typographic dashes and quotes are converted to plain ASCII, navigation and table-of-contents text is dropped, and tables become `col | col` lines.
2. **Index**: BM25 over `section + text`, plus `nomic-embed-text` vectors (with the model's `search_document:` and `search_query:` prefixes).
3. **Role filter** ([rbac.py](src/compliance_copilot/rbac.py)): every chunk has a clearance level (`public` < `internal` < `compliance-only`) and a role can read its own level and below. Chunks above the role's level are removed *before* ranking, so they never reach the LLM.
4. **Retrieve** ([retrieve.py](src/compliance_copilot/retrieve.py)): the default is plain vector search. BM25, hybrid (RRF, weighted RRF and normalised-score fusion), LLM reranking and query rewriting are also available and were evaluated (see below).
5. **Gate**: if the best cosine score among everything the role may read is below `MIN_VECTOR_SCORE`, the question is refused without calling the LLM.
6. **Grounded answer** ([answer.py](src/compliance_copilot/answer.py)): the model must return JSON with the answer and a verbatim quote for every source it cites. The code checks each quote against the cited chunk. If any quote fails, or an `[S#]` tag has no verified quote, the answer is refused.
7. **Audit log**: only the redacted question, role, refusal flag and reason, and chunk ids are logged ([pii.py](src/compliance_copilot/pii.py) uses regexes with Luhn checks for SIN and card numbers).

## Example session

Real output of `uv run copilot` (default vector mode, one question per run). The full transcript is in [docs/example_session.txt](docs/example_session.txt).

**An answered question with citation** (analyst):

```text
$ uv run copilot --role analyst   # question: What is the 24-hour rule for large cash transactions?
role=analyst mode=vector chunks=551  (Ctrl+C to quit)
Ask: 
The 24-hour rule requires submitting a Large Cash Transaction Report when two or more cash transactions of $10,000 or more are received within a consecutive 24-hour period, involving the same person or entity, a third party, or the same beneficiary [S1].
  [S1] FINTRAC LCTR (v2024-01-19), 3. When to submit a Large Cash Transaction Report > 24-hour rule
Ask: 
```

The citation points to the right section. One thing to notice: the answer says "two or more cash transactions of $10,000 or more", but the source says two or more amounts that **total** $10,000 or more. The quote check can't catch a paraphrase that shifts the meaning slightly, which is why it isn't entailment (see Limitations).

**A refusal** (a question outside the documents, refused by the cosine gate before the model is called):

```text
$ uv run copilot --role analyst   # question: How do I file a GST return with the CRA?
role=analyst mode=vector chunks=551  (Ctrl+C to quit)
Ask: 
I can't answer that from the indexed documents available to your role.
Ask: 
```

**The role filter** (the same question about the synthetic internal policy):

```text
$ uv run copilot --role analyst   # question: How often does our internal policy require production models to be re-reviewed by the validation team?
role=analyst mode=vector chunks=551  (Ctrl+C to quit)
Ask: 
I can't answer that from the indexed documents available to your role.
Ask: 
```

```text
$ uv run copilot --role compliance-officer   # question: How often does our internal policy require production models to be re-reviewed by the validation team?
role=compliance-officer mode=vector chunks=551  (Ctrl+C to quit)
Ask: 
The internal policy requires production models to be re-reviewed by the validation team at least annually, with high-risk models reviewed every six months [S1].
  [S1] SYN-INT-001 (v1), 2. Model inventory review
Ask: 
```

The analyst role can't see the compliance-only policy, so retrieval never returns it and the model refuses. I first tried a different question on this policy ("How quickly must an analyst escalate a suspected money laundering transaction internally?"). The analyst was refused as expected, but the compliance-officer was also refused because of a quote-check bug (see Limitations), so I used the question above for the demo.

## Results

All numbers come from the scripts in [eval/](eval/). Every question, its expected section and a supporting quote from the source text are in [golden.jsonl](eval/golden.jsonl) and [golden_heldout.jsonl](eval/golden_heldout.jsonl). A retrieval **hit** means a retrieved chunk sits under an expected section path of the expected document. Counts are shown as `hits/questions (fraction)`.

### Held-out set (headline, run once)

> **Note on a fix made after this run:** the quote-check bug described under Limitations was found after this run and fixed in commit `454fc49`. The numbers below are the original one-shot results. I did not re-run the held-out set and its lock is untouched.

The set has 15 answerable questions and 10 banking-adjacent questions the documents don't answer. Five of the answerable questions were written during development. The other **10 were written separately from the code and the retrieval system** (labelled `independent`, with per-question labels in [results_heldout.md](eval/results_heldout.md)). The set was locked and run once, after all tuning and after the default configuration was fixed (vector search, quote-verified grounding, `MIN_VECTOR_SCORE = 0.693`). Nothing was changed afterwards.

**Retrieval**

| System | Questions | hit@1 | hit@5 | hit@10 | MRR |
|---|---|---|---|---|---|
| BM25 | keyword (n=7) | 6/7 (0.86) | 7/7 (1.00) | 7/7 (1.00) | 0.929 |
| BM25 | paraphrase (n=8) | 2/8 (0.25) | 6/8 (0.75) | 7/8 (0.88) | 0.423 |
| BM25 | all (n=15) | 8/15 (0.53) | 13/15 (0.87) | 14/15 (0.93) | 0.659 |
| Vector **(default)** | keyword (n=7) | 6/7 (0.86) | 7/7 (1.00) | 7/7 (1.00) | 0.929 |
| Vector **(default)** | paraphrase (n=8) | 2/8 (0.25) | 6/8 (0.75) | 7/8 (0.88) | 0.469 |
| Vector **(default)** | all (n=15) | 8/15 (0.53) | 13/15 (0.87) | 14/15 (0.93) | 0.683 |
| Hybrid (RRF 1:1) | keyword (n=7) | 7/7 (1.00) | 7/7 (1.00) | 7/7 (1.00) | 1.000 |
| Hybrid (RRF 1:1) | paraphrase (n=8) | 3/8 (0.38) | 7/8 (0.88) | 8/8 (1.00) | 0.568 |
| Hybrid (RRF 1:1) | all (n=15) | 10/15 (0.67) | 14/15 (0.93) | 15/15 (1.00) | 0.769 |
| Naive baseline (strict) | keyword (n=7) | 2/7 (0.29) | 3/7 (0.43) | 4/7 (0.57) | 0.338 |
| Naive baseline (strict) | paraphrase (n=8) | 1/8 (0.12) | 4/8 (0.50) | 5/8 (0.62) | 0.275 |
| Naive baseline (strict) | all (n=15) | 3/15 (0.20) | 7/15 (0.47) | 9/15 (0.60) | 0.304 |
| Naive baseline (lenient) | keyword (n=7) | 4/7 (0.57) | 4/7 (0.57) | 5/7 (0.71) | 0.595 |
| Naive baseline (lenient) | paraphrase (n=8) | 3/8 (0.38) | 5/8 (0.62) | 7/8 (0.88) | 0.516 |
| Naive baseline (lenient) | all (n=15) | 7/15 (0.47) | 9/15 (0.60) | 12/15 (0.80) | 0.553 |

**End to end** (default system, analyst role)

| Metric | keyword | paraphrase | all |
|---|---|---|---|
| Answered | 7/7 (1.00) | 5/8 (0.62) | 12/15 (0.80) |
| Answered and cites an expected section | 6/7 (0.86) | 4/8 (0.50) | 10/15 (0.67) |
| Answered, cites expected section, quote verified | 6/7 (0.86) | 4/8 (0.50) | 10/15 (0.67) |
| Hard negatives refused (10 questions, not split by type) | | | 10/10 (1.00) |
| Mean seconds per answer | | | 3.5 |

The 10 hard negatives (interest rates, down payments, CRA tax, Basel, CDIC, PIPEDA and so on) were all refused, every one by the cosine gate.

**How to read these results**

- Vector search won on the dev and test splits (below). On the independently written held-out questions, **plain hybrid (RRF 1:1) did better** (hit@5 14/15 vs 13/15, MRR 0.769 vs 0.683). With 15 questions, one question moves hit@5 by 0.07, so these differences are **within noise**. The default stayed vector because I fixed it before the held-out run and didn't change it afterwards.
- Paraphrased questions are the weak spot in every system (vector hit@1 on held-out paraphrases: 2/8).
- Two answerable held-out questions were refused only because their best cosine fell under the gate (see the threshold table). One more was refused for insufficient evidence.
- Two questions were answered with a verified quote but cited a different section than I expected. That can be a legitimate alternative section, because the quote check only proves the quoted text is in the cited chunk.
- The naive baseline is `baseline/rag_baseline.py` re-run on the same documents (blank-line paragraphs, embeddings only, no metadata, no role filter). It is scored two ways. *Strict* means the retrieved paragraph contains at least 60% of an expected chunk. *Lenient* means strict, or the paragraph lies at least 80% inside an expected chunk. **I added the lenient rule after seeing the strict numbers**, because the baseline's paragraphs are smaller than my chunks. The baseline also has no role filter, and it returned the restricted policy in its top 3 for 4 of 4 restricted questions.

<details>
<summary><b>Dev and test splits</b> (used for tuning, shown for transparency, click to expand)</summary>


The 30 answerable questions in `golden.jsonl` are split into 15 dev and 15 test. Dev was used to choose `MIN_VECTOR_SCORE`, the fusion weights and the quote-check prompt. Test wasn't used to choose thresholds or weights, but I did look at its failures while debugging and used it to decide which variants to keep, so treat it as a development set too. All questions were written during development, from the downloaded text.

**TEST split**

| System | Questions | hit@1 | hit@5 | hit@10 | MRR |
|---|---|---|---|---|---|
| BM25 | keyword (n=7) | 5/7 (0.71) | 6/7 (0.86) | 7/7 (1.00) | 0.804 |
| BM25 | paraphrase (n=8) | 3/8 (0.38) | 5/8 (0.62) | 6/8 (0.75) | 0.457 |
| BM25 | all (n=15) | 8/15 (0.53) | 11/15 (0.73) | 13/15 (0.87) | 0.619 |
| Vector | keyword (n=7) | 6/7 (0.86) | 7/7 (1.00) | 7/7 (1.00) | 0.929 |
| Vector | paraphrase (n=8) | 6/8 (0.75) | 8/8 (1.00) | 8/8 (1.00) | 0.875 |
| Vector | all (n=15) | 12/15 (0.80) | 15/15 (1.00) | 15/15 (1.00) | 0.900 |
| Hybrid (RRF 1:1) | keyword (n=7) | 6/7 (0.86) | 6/7 (0.86) | 7/7 (1.00) | 0.875 |
| Hybrid (RRF 1:1) | paraphrase (n=8) | 4/8 (0.50) | 6/8 (0.75) | 6/8 (0.75) | 0.625 |
| Hybrid (RRF 1:1) | all (n=15) | 10/15 (0.67) | 12/15 (0.80) | 13/15 (0.87) | 0.742 |
| Hybrid weighted RRF (bm25 x0.25) | keyword (n=7) | 6/7 (0.86) | 7/7 (1.00) | 7/7 (1.00) | 0.929 |
| Hybrid weighted RRF (bm25 x0.25) | paraphrase (n=8) | 5/8 (0.62) | 7/8 (0.88) | 8/8 (1.00) | 0.750 |
| Hybrid weighted RRF (bm25 x0.25) | all (n=15) | 11/15 (0.73) | 14/15 (0.93) | 15/15 (1.00) | 0.833 |
| Naive baseline (strict) | keyword (n=7) | 1/7 (0.14) | 4/7 (0.57) | 4/7 (0.57) | 0.255 |
| Naive baseline (strict) | paraphrase (n=8) | 1/8 (0.12) | 1/8 (0.12) | 2/8 (0.25) | 0.141 |
| Naive baseline (strict) | all (n=15) | 2/15 (0.13) | 5/15 (0.33) | 6/15 (0.40) | 0.194 |
| Naive baseline (lenient) | keyword (n=7) | 2/7 (0.29) | 5/7 (0.71) | 7/7 (1.00) | 0.445 |
| Naive baseline (lenient) | paraphrase (n=8) | 3/8 (0.38) | 5/8 (0.62) | 6/8 (0.75) | 0.516 |
| Naive baseline (lenient) | all (n=15) | 5/15 (0.33) | 10/15 (0.67) | 13/15 (0.87) | 0.483 |

**DEV split**

| System | Questions | hit@1 | hit@5 | hit@10 | MRR |
|---|---|---|---|---|---|
| BM25 | keyword (n=8) | 7/8 (0.88) | 8/8 (1.00) | 8/8 (1.00) | 0.906 |
| BM25 | paraphrase (n=7) | 3/7 (0.43) | 4/7 (0.57) | 6/7 (0.86) | 0.532 |
| BM25 | all (n=15) | 10/15 (0.67) | 12/15 (0.80) | 14/15 (0.93) | 0.732 |
| Vector | keyword (n=8) | 8/8 (1.00) | 8/8 (1.00) | 8/8 (1.00) | 1.000 |
| Vector | paraphrase (n=7) | 5/7 (0.71) | 6/7 (0.86) | 6/7 (0.86) | 0.786 |
| Vector | all (n=15) | 13/15 (0.87) | 14/15 (0.93) | 14/15 (0.93) | 0.900 |
| Hybrid (RRF 1:1) | keyword (n=8) | 7/8 (0.88) | 8/8 (1.00) | 8/8 (1.00) | 0.917 |
| Hybrid (RRF 1:1) | paraphrase (n=7) | 4/7 (0.57) | 7/7 (1.00) | 7/7 (1.00) | 0.714 |
| Hybrid (RRF 1:1) | all (n=15) | 11/15 (0.73) | 15/15 (1.00) | 15/15 (1.00) | 0.822 |
| Hybrid weighted RRF (bm25 x0.25) | keyword (n=8) | 8/8 (1.00) | 8/8 (1.00) | 8/8 (1.00) | 1.000 |
| Hybrid weighted RRF (bm25 x0.25) | paraphrase (n=7) | 6/7 (0.86) | 6/7 (0.86) | 6/7 (0.86) | 0.857 |
| Hybrid weighted RRF (bm25 x0.25) | all (n=15) | 14/15 (0.93) | 14/15 (0.93) | 14/15 (0.93) | 0.933 |
| Naive baseline (strict) | keyword (n=8) | 3/8 (0.38) | 5/8 (0.62) | 6/8 (0.75) | 0.479 |
| Naive baseline (strict) | paraphrase (n=7) | 1/7 (0.14) | 1/7 (0.14) | 2/7 (0.29) | 0.157 |
| Naive baseline (strict) | all (n=15) | 4/15 (0.27) | 6/15 (0.40) | 8/15 (0.53) | 0.329 |
| Naive baseline (lenient) | keyword (n=8) | 5/8 (0.62) | 8/8 (1.00) | 8/8 (1.00) | 0.771 |
| Naive baseline (lenient) | paraphrase (n=7) | 3/7 (0.43) | 4/7 (0.57) | 5/7 (0.71) | 0.514 |
| Naive baseline (lenient) | all (n=15) | 8/15 (0.53) | 12/15 (0.80) | 13/15 (0.87) | 0.651 |

End-to-end on these splits (default system = vector, quote-verified grounding):

| Split | Type | Answered | Cites expected section | Answered + cites expected + quote verified | Mean s/answer |
|---|---|---|---|---|---|
| dev | keyword | 7/8 (0.88) | 7/8 (0.88) | 7/8 (0.88) | 4.5 |
| dev | paraphrase | 7/7 (1.00) | 6/7 (0.86) | 6/7 (0.86) | 4.1 |
| dev | all | 14/15 (0.93) | 13/15 (0.87) | 13/15 (0.87) | 4.3 |
| test | keyword | 6/7 (0.86) | 6/7 (0.86) | 6/7 (0.86) | 4.3 |
| test | paraphrase | 7/8 (0.88) | 6/8 (0.75) | 6/8 (0.75) | 3.5 |
| test | all | 13/15 (0.87) | 12/15 (0.80) | 12/15 (0.80) | 3.9 |

| Safety check | dev | test |
|---|---|---|
| Off-topic / hard-negative questions refused | 10/10 (1.00) | 4/4 (1.00) |
| Restricted question refused for customer-service | 2/2 (1.00) | 2/2 (1.00) |
| Restricted question refused for analyst | 2/2 (1.00) | 2/2 (1.00) |
| Restricted question answered + correct citation for compliance-officer | 1/2 (0.50) | 1/2 (0.50) |
| Restricted text found in a non-compliance role's context (all runs) | 0 | (both splits) |

</details>

I also tried several other variants and did not adopt them (details in [exp_fusion.md](eval/exp_fusion.md) and [exp_llm.md](eval/exp_llm.md)). Weighted RRF and normalised-score fusion (weights chosen on dev only) didn't beat plain vector search on test. LLM reranking of the top 20 added about 3 seconds per query and gave inconsistent results (dev MRR 0.843 vs 0.900, test 0.933 vs 0.900 for vector). LLM query rewriting was worse on both splits.

Quote-verified grounding was adopted as a fail-closed safety check: an answer whose quote isn't found in the cited chunk is refused. An earlier comparison against tag-only citations ran on a different retrieval setup and its numbers aren't in the committed result files, so I don't quote any here.

### Refusal threshold (report only)

I chose `MIN_VECTOR_SCORE` = 0.693 on the dev split, as the midpoint of the range that separated dev answerable questions from dev negatives. Here is how other values would behave on the 30 dev and test answerable questions and 14 dev and test banking-adjacent negatives (best-cosine scores, vector mode):

| MIN_VECTOR_SCORE | answerable questions falsely refused (of 30) | ...of which test (of 15) | hard negatives let through to the LLM (of 14) |
|---|---|---|---|
| 0.600 | 0 | 0 | 7 |
| 0.650 | 0 | 0 | 2 |
| 0.680 | 0 | 0 | 1 |
| **0.693 (current)** | 1 | 1 | 0 |
| 0.700 | 1 | 1 | 0 |
| 0.720 | 4 | 2 | 0 |
| 0.750 | 7 | 4 | 0 |

The usable window is only about 0.02 wide, and the held-out set showed that real questions can fall under it. 2 of 15 independent answerable questions were falsely refused at 0.693. I didn't recompute the held-out cosine scores, to keep that set untouched. Negatives that slip past the gate are still caught by the model's `INSUFFICIENT_EVIDENCE` answer and the quote check, but that second line of defence is a 4B model.

### Ragas (faithfulness and answer relevancy)

[eval/ragas_eval.py](eval/ragas_eval.py) scored the **28 answered dev and test answers** with Ragas 0.4.4 (2 were refused and not scored). The judge model is configurable (`--judge-model` or `RAGAS_JUDGE_MODEL`). The run below used the default, which is the **same 4B model that wrote the answers**.

| Metric | Mean | dev (n=15) | test (n=13) |
|---|---|---|---|
| Faithfulness | **0.82** | 0.80 | 0.85 |
| Answer relevancy | **0.89** | 0.90 | 0.89 |

**This is not proof of faithfulness.** A 4B model judging its own output is noisy and probably lenient. Scoring the same answers twice gave a mean absolute difference of 0.03 in faithfulness, which measures repeatability and not accuracy. Ragas also only sees chunk *text*, not the section heading, so correct answers can be marked unfaithful. For t12 ("what do we call the employee who relies on a model's results?") the correct answer "model user" scored **0.00**, because the term only appears in the heading. The list-heavy d13 scored 0.29. Treat these numbers as a rough sanity check and run `--judge-model` with a stronger model for a firmer one. The citation and quote checks above, not Ragas, are the project's grounding mechanism.

## Documents and versions

Fetched on 2026-12-18 from the official sites. This is Government of Canada material, so the downloaded copies are **not committed**. Run `scripts/fetch_docs.py` to get them. The synthetic internal policy is original demo text and is committed.

| doc_id | Title | Pinned version | Source |
|---|---|---|---|
| OSFI E-23 | Guideline E-23 - Model Risk Management (2027) | published 2025-09-11, **effective 2027-05-01** | https://www.osfi-bsif.gc.ca/en/guidance/guidance-library/guideline-e-23-model-risk-management-2027 (PDF: https://www.osfi-bsif.gc.ca/en/print/pdf/node/1893) |
| FINTRAC Compliance Program | Compliance program requirements | page Date Modified 2024-10-11 | https://fintrac-canafe.canada.ca/guidance-directives/compliance-conformite/Guide4/4-eng |
| FINTRAC Risk Assessment | Risk assessment guidance | 2021-01-04 | https://fintrac-canafe.canada.ca/guidance-directives/compliance-conformite/rba/rba-eng |
| FINTRAC STR | Reporting suspicious transactions to FINTRAC | 2025-05-22 | https://fintrac-canafe.canada.ca/guidance-directives/transaction-operation/str-dod/str-dod-eng |
| FINTRAC LCTR | Reporting large cash transactions to FINTRAC | 2024-01-19 | https://fintrac-canafe.canada.ca/guidance-directives/transaction-operation/lctr-doie/lctr-doie-eng |
| SYN-INT-001 | Synthetic internal policy (fictional, `compliance-only`) | 1 | `data/raw/synthetic_internal_policy.md` |

## Limitations

- **E-23 version.** The pinned Guideline E-23 is the 2027 revision, which **takes effect on 2027-05-01**. The **2017** guideline (*Enterprise-Wide Model Risk Management for Deposit-Taking Institutions*) is still the one in force today and isn't included. Answers describe the 2027 text, not current legal obligations.
- **Pinned, possibly stale sources.** FINTRAC pages change. The pinned "Date Modified" values are in `manifest.json` and `fetch_docs.py` warns if a live page differs. A secondary source mentioned 2026 amendments to FINTRAC's compliance-program requirements that aren't in the copy I fetched, and I didn't use them.
- **RBAC is simulated.** Role-based access is a clearance tag on documents that are all public, plus one synthetic internal policy written for the demo. There's no authentication, no real entitlement system and no network isolation, and roles are a command-line argument. It demonstrates filtering *before* ranking. It isn't security.
- **The quote check is not entailment.** A quote is accepted if its verbatim prefix (at least 25 characters and at least 70% of what the model wrote) occurs in the cited chunk. That shows the cited passage contains that text. It doesn't show that the answer follows from it. I loosened it from "whole quote exactly" because the 4B model often copies correctly and then drifts at the end.
- **A quote-check bug caused false refusals (fixed after the held-out run).** The 4B model sometimes pads a correct, fully verbatim quote with literal `\n` characters until it hits its length cap. The padding pushed the verbatim part below the 70% share and the answer was refused. This happened every time on the escalation question for the compliance-officer role.
  The fix is labelled **post-held-out** (commit `454fc49`). It strips literal `\n`, `\r` and `\t` sequences from the quote before verification, and the 25-character minimum and the 70% share are unchanged. I found the bug after the one-shot held-out run, so **the held-out table above is the pre-fix result and wasn't re-run**. Re-running dev and test end to end (`eval/results_postfix.md`) answered one more dev question (14/15 -> 15/15 answered, 13/15 -> 14/15 cited and verified) and the compliance-officer escalation question. Retrieval and every other end-to-end number were unchanged. The dev and test end-to-end tables in this README are the pre-fix numbers (`eval/results.md`).
- **Weak paraphrase retrieval.** In every system I tested, reworded questions are much harder than questions that use the documents' terms (held-out paraphrase hit@1: 2/8 for vector).
- **False refusals from the cosine gate.** The usable window is about 0.02 wide, so legitimate questions are sometimes refused (see the threshold table). It's a trade-off, not a solved problem.
- **Small evaluation sets.** There are 15 questions per split, and one question changes hit@5 by 0.07. Most differences between systems are within noise.
- **Questions were not reviewed by a compliance professional.** Dev and test questions were written during development, with the documents in view. Five held-out questions were also written during development, and ten were written separately from the code and the retrieval system and run once. None were written by a compliance professional, and the expected sections weren't reviewed by one.
- **Run-to-run variation.** Even at temperature 0, local runs vary slightly. The same restricted question was answered in one run and refused on a quote check in another.
- **Role-restricted question labels.** Some restricted-policy questions can legitimately be answered from public text (E-23 on model review frequency), so "answered for analyst" isn't always a leak. The leak metric (restricted text in a non-compliance role's context) was 0 in every run.
- **No claim of zero hallucinations.** The retrieval gate, citations, quote check and refusal reduce unsupported answers. They don't eliminate them.
- **Not tested:** other languages (the sources are English only), exact-identifier lookups where BM25 might matter more, large corpora, concurrent use, and latency under load.

## Setup and reproduction

Requirements: Python >= 3.11 (the repo pins 3.12), [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com) running on `localhost:11434`.

```bash
uv sync                               # add `--extra eval` for the Ragas script
ollama pull nomic-embed-text
ollama pull qwen3:4b-instruct
uv run python scripts/fetch_docs.py   # downloads the pinned OSFI/FINTRAC documents into data/raw/ (git-ignored)
uv run copilot-ingest                 # chunks + embeddings -> data/index/ (git-ignored), prints chunks per document
uv run copilot --role analyst         # roles: customer-service | analyst | compliance-officer, --mode vector|bm25|hybrid
```

Try the role filter: ask `How quickly must an analyst escalate a suspected money laundering transaction internally?` as `analyst` (refused) and as `compliance-officer` (answered from the synthetic policy).

Evaluation (each run that calls the LLM takes several minutes on a laptop):

```bash
uv run python eval/run_eval.py --tune                                             # dev-only: choose MIN_VECTOR_SCORE
uv run python eval/run_eval.py --systems bm25,vector,hybrid,hybrid-wrrf --e2e-system vector --grounding quote   # -> eval/results.md
uv run python eval/experiments.py --systems vector,hybrid-wrrf,vector+rerank --out my_experiment                  # retrieval-only variants
uv run python eval/ragas_eval.py --split all --repeat 2                           # needs --extra eval -> eval/ragas_results.md
uv run python eval/run_heldout.py --confirm-final                                 # ONE-SHOT, already used (eval/.heldout_used)
```

The held-out run refuses to execute twice. To evaluate on genuinely new data, write a new held-out file rather than deleting the lock.
`docs/smoke_test.py` runs a small question x role x mode matrix and writes `docs/smoke_test_output*.md`.

Privacy: `audit.log` and `data/index/` are git-ignored. Queries are scrubbed (SIN and card numbers need a valid Luhn checksum) before they're logged or sent to the model. Regex redaction doesn't catch names or addresses.

## Repository layout

```
src/compliance_copilot/   ingest.py  retrieve.py  rbac.py  pii.py  answer.py  llm_assist.py  embed.py  config.py  cli.py
scripts/fetch_docs.py     downloads the pinned public documents
data/raw/                 manifest.json + synthetic_internal_policy.md (documents are fetched, not committed)
eval/                     golden.jsonl  golden_heldout.jsonl  run_eval.py  experiments.py  run_heldout.py  ragas_eval.py  results*.md
baseline/rag_baseline.py  the original naive prototype
docs/                     smoke-test script and outputs
```
