"""Ragas faithfulness + answer-relevancy scoring of the copilot's answers (needs: uv sync --extra eval).

    uv run python eval/ragas_eval.py --split test
    uv run python eval/ragas_eval.py --judge-model qwen3:8b --judge-base-url http://localhost:11434   # a stronger judge, if pulled
    RAGAS_JUDGE_MODEL=... uv run python eval/ragas_eval.py

The JUDGE MODEL IS CONFIGURABLE (--judge-model / RAGAS_JUDGE_MODEL, default = the same local 4B chat model that writes the
answers). A 4B judge scoring a 4B generator is noisy and self-favouring; treat the numbers as a rough signal, not a measurement.
Answers that were refused are not scored (reported separately). The "[S1]" citation tags are stripped before scoring.
Only the golden answerable questions are used; the locked held-out set is never read here.
"""
import argparse
import json
import math
import os
import re
import sys
import time
import warnings
from pathlib import Path

import numpy as np

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from compliance_copilot import config  # noqa: E402
from compliance_copilot.answer import answer  # noqa: E402
from compliance_copilot.retrieve import Index  # noqa: E402
from configs import CONFIGS, DEFAULT_SYSTEM  # noqa: E402
from run_eval import EVAL, load_jsonl  # noqa: E402


def build_samples(index, items, system):
    cfg = CONFIGS[system]
    opts = {k: v for k, v in cfg.items() if k != "mode"}
    samples, skipped = [], []
    for g in items:
        r = answer(index, g["question"], "analyst", cfg["mode"], **opts)
        if r["refused"]:
            skipped.append({"id": g["id"], "reason": r["refusal_reason"]})
            continue
        text = re.sub(r"\s*\[S\d+\]", "", r["answer"]).strip()
        samples.append({"id": g["id"], "split": g["split"], "type": g["type"], "question": g["question"],
                        "response": text, "contexts": r["contexts"]})
        print("answered", g["id"], flush=True)
    return samples, skipped


def score(samples, judge_model, base_url, embed_model, timeout):
    from langchain_ollama import ChatOllama, OllamaEmbeddings
    from ragas import EvaluationDataset, SingleTurnSample, evaluate
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import Faithfulness, ResponseRelevancy
    from ragas.run_config import RunConfig

    llm = LangchainLLMWrapper(ChatOllama(model=judge_model, base_url=base_url, temperature=0, num_ctx=8192))
    emb = LangchainEmbeddingsWrapper(OllamaEmbeddings(model=embed_model, base_url=base_url))
    ds = EvaluationDataset(samples=[SingleTurnSample(user_input=s["question"], response=s["response"], retrieved_contexts=s["contexts"]) for s in samples])
    res = evaluate(ds, metrics=[Faithfulness(), ResponseRelevancy()], llm=llm, embeddings=emb,
                   run_config=RunConfig(timeout=timeout, max_workers=1, max_retries=2), raise_exceptions=False, show_progress=True)
    df = res.to_pandas()
    fcol = next(c for c in df.columns if c.startswith("faithfulness"))
    rcol = next(c for c in df.columns if "relevancy" in c)
    return [None if (isinstance(v, float) and math.isnan(v)) else float(v) for v in df[fcol]], \
           [None if (isinstance(v, float) and math.isnan(v)) else float(v) for v in df[rcol]]


def mean(xs):
    xs = [x for x in xs if x is not None]
    return f"{np.mean(xs):.2f}" if xs else "n/a"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test", choices=["dev", "test", "all"])
    ap.add_argument("--system", default=DEFAULT_SYSTEM)
    ap.add_argument("--judge-model", default=os.environ.get("RAGAS_JUDGE_MODEL", config.CHAT_MODEL))
    ap.add_argument("--judge-base-url", default=os.environ.get("RAGAS_JUDGE_URL", config.OLLAMA))
    ap.add_argument("--embed-model", default=config.EMBED_MODEL)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--repeat", type=int, default=1, help="score the same samples N times to estimate judge noise")
    ap.add_argument("--out", default="ragas_results")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    items = [g for g in load_jsonl(EVAL / "golden.jsonl") if g["category"] == "answerable" and (a.split == "all" or g["split"] == a.split)]
    if a.limit:
        items = items[:a.limit]
    index = Index()
    samples, skipped = build_samples(index, items, a.system)
    runs = []
    t0 = time.time()
    for i in range(a.repeat):
        f, r = score(samples, a.judge_model, a.judge_base_url, a.embed_model, a.timeout)
        runs.append((f, r))
        print(f"judge run {i + 1}: faithfulness {mean(f)}, relevancy {mean(r)}", flush=True)
    dt = time.time() - t0
    same = a.judge_model == config.CHAT_MODEL
    L = [f"# Ragas scores ({a.split} split, system = {a.system}, quote-verified grounding)\n",
         f"**Judge model: `{a.judge_model}`**" + (" - the SAME model that generates the answers (self-judging)" if same else "") +
         f"; answer-relevancy embeddings: `{a.embed_model}`. {len(samples)} answered questions scored, {len(skipped)} refused and not scored "
         f"({', '.join(s['id'] + ':' + str(s['reason']) for s in skipped) or 'none'}).\n",
         "> **Caveat:** a 4B local model is a noisy, lenient and self-favouring judge for Ragas (it has to extract statements and run "
         "entailment checks in structured JSON). Treat these as a rough sanity signal. They are not evidence of 'zero hallucinations', "
         "they do not replace the citation / quote-verification checks, and scores from a different judge are not comparable. "
         "Re-run with `--judge-model` set to a stronger model for a firmer number.\n",
         "| Metric | Mean (NaN excluded) | Scored | NaN |\n|---|---|---|---|"]
    f, r = runs[0]
    L.append(f"| Faithfulness | {mean(f)} | {sum(x is not None for x in f)}/{len(f)} | {sum(x is None for x in f)} |")
    L.append(f"| Answer relevancy | {mean(r)} | {sum(x is not None for x in r)}/{len(r)} | {sum(x is None for x in r)} |")
    for sp in ("dev", "test"):
        idx = [i for i, x in enumerate(samples) if x["split"] == sp]
        if idx:
            L.append(f"| &nbsp;&nbsp;{sp} split only (n={len(idx)}) | faithfulness {mean([f[i] for i in idx])}, relevancy {mean([r[i] for i in idx])} | | |")
    if a.repeat > 1:
        d = [abs(x - y) for x, y in zip(runs[0][0], runs[1][0]) if x is not None and y is not None]
        d2 = [abs(x - y) for x, y in zip(runs[0][1], runs[1][1]) if x is not None and y is not None]
        L.append(f"\nJudge repeatability (same samples scored twice): mean |difference| faithfulness {np.mean(d):.2f}, relevancy {np.mean(d2):.2f}.")
    L.append(f"\nScoring took {dt / 60:.1f} min.\n\n| id | type | faithfulness | relevancy | answer (first 120 chars) |\n|---|---|---|---|---|")
    for s, x, y in zip(samples, f, r):
        L.append(f"| {s['id']} | {s['type']} | {'NaN' if x is None else f'{x:.2f}'} | {'NaN' if y is None else f'{y:.2f}'} | {s['response'][:120].replace('|', '/')} |")
    (EVAL / f"{a.out}.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    (EVAL / f"{a.out}.json").write_text(json.dumps({"judge": a.judge_model, "samples": samples, "skipped": skipped, "runs": runs}, ensure_ascii=False), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
