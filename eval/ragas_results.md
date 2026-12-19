# Ragas scores (all split, system = vector, quote-verified grounding)

**Judge model: `qwen3:4b-instruct`** - the SAME model that generates the answers (self-judging); answer-relevancy embeddings: `nomic-embed-text`. 28 answered questions scored, 2 refused and not scored (t03:quote_not_in_chunk, t08:below_min_vector_score).

> **Caveat:** a 4B local model is a noisy, lenient and self-favouring judge for Ragas (it has to extract statements and run entailment checks in structured JSON). Treat these as a rough sanity signal. They are not evidence of 'zero hallucinations', they do not replace the citation / quote-verification checks, and scores from a different judge are not comparable. Re-run with `--judge-model` set to a stronger model for a firmer number.

| Metric | Mean (NaN excluded) | Scored | NaN |
|---|---|---|---|
| Faithfulness | 0.82 | 28/28 | 0 |
| Answer relevancy | 0.89 | 28/28 | 0 |
| &nbsp;&nbsp;dev split only (n=15) | faithfulness 0.80, relevancy 0.90 | | |
| &nbsp;&nbsp;test split only (n=13) | faithfulness 0.85, relevancy 0.89 | | |

Judge repeatability (same samples scored twice): mean |difference| faithfulness 0.03, relevancy 0.00.

Scoring took 9.3 min.

| id | type | faithfulness | relevancy | answer (first 120 chars) |
|---|---|---|---|---|
| d01 | keyword | 1.00 | 0.84 | The model inventory contains all models with non-negligible inherent risk, including key details such as model ID, name, |
| d02 | keyword | 1.00 | 0.96 | A copy of a Large Cash Transaction Report must be kept for at least 5 years from the date the report was created. |
| d03 | keyword | 1.00 | 0.78 | Foreign currency cash is converted to Canadian dollars using the Bank of Canada's published exchange rate at the time of |
| d04 | keyword | 0.50 | 0.93 | A two-year effectiveness review is a mandatory evaluation conducted every two years to assess whether a compliance progr |
| d05 | keyword | 1.00 | 0.93 | Model decommission involves formally retiring a model from active use, with reasons such as performance issues, business |
| d06 | keyword | 1.00 | 1.00 | Inherent risk is the risk before any controls are applied, while residual risk is the risk that remains after controls a |
| d07 | keyword | 1.00 | 1.00 | No, there is no monetary threshold for submitting a Suspicious Transaction Report. |
| d08 | keyword | 0.67 | 0.89 | The model approval decision involves assessing whether the model is suitable for production use based on its intended us |
| d09 | paraphrase | 1.00 | 0.87 | We must keep a copy of a filed suspicious transaction report for at least 5 years after the day the report is sent. |
| d10 | paraphrase | 1.00 | 0.97 | No, cheques do not count as cash when determining if a deposit is a large cash transaction. |
| d11 | paraphrase | 0.50 | 0.84 | In a very small business with no employees or agents, the owner can take on the role of running the anti-money-launderin |
| d12 | paraphrase | 0.50 | 0.94 | Yes, a bank can skip filing a Large Cash Transaction Report when receiving big cash deposits from another bank, as such  |
| d13 | paraphrase | 0.29 | 0.80 | An institution should always log the model ID, name, key features, risk rating, owner, developer, origin, version, deplo |
| d14 | paraphrase | 0.50 | 0.78 | You must resubmit the revised report within 20 days of the date you made the request for change. |
| d15 | paraphrase | 1.00 | 0.95 | A model rated as riskier should face heavier governance requirements because the inherent model risk rating drives the i |
| t01 | keyword | 1.00 | 0.70 | A model is an application of theoretical, empirical, judgmental assumptions or statistical techniques that processes inp |
| t02 | keyword | 1.00 | 0.77 | Effective MRM is expected to ensure model risk is well understood and managed across the enterprise, managed using a ris |
| t04 | keyword | 1.00 | 0.82 | Enhanced measures are additional controls and processes implemented to manage and reduce risks associated with high-risk |
| t05 | keyword | 0.83 | 0.97 | Risk tolerance in the RBA cycle is the level of risk exposure an organization is willing to accept, which guides the dev |
| t06 | keyword | 0.67 | 0.94 | As soon as practicable means completing the necessary measures to establish reasonable grounds to suspect a transaction  |
| t07 | keyword | 1.00 | 0.93 | A Large Cash Transaction Report must be submitted within 15 calendar days of receiving the cash. |
| t09 | paraphrase | 1.00 | 0.82 | You must continue to report the transactions as long as suspicion remains, and periodically reassess the client to verif |
| t10 | paraphrase | 1.00 | 0.95 | We must re-test our risk-based approach and policies at least every two years to ensure they remain effective and aligne |
| t11 | paraphrase | 0.75 | 0.99 | An institution should not keep using a model that adds no value because it fails to meet the requirement of being approp |
| t12 | paraphrase | 0.00 | 0.98 | The employee who relies on a model's results to make business decisions is called the model user. |
| t13 | paraphrase | 1.00 | 0.78 | An established fact is an event, action, or occurrence that exists or is known to have happened, not an opinion. Example |
| t14 | paraphrase | 1.00 | 0.91 | Several smaller cash deposits must be added together into one reportable event when they total $10,000 or more within a  |
| t15 | paraphrase | 0.75 | 1.00 | Yes, the model risk guideline covers branches of foreign banks operating in Canada, as it applies to all federally regul |
