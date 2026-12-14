"""RAGAS metrics and perplexity for the answerable questions. Run: python -m eval.ragas_eval

Refused questions have no answer to score, so they are counted separately.
The judge is the same local model that writes the answers, so read scores as relative.
"""
import json
import math
import os
import warnings
from pathlib import Path

os.environ.setdefault("RAGAS_DO_NOT_TRACK", "true")  # no usage telemetry
warnings.filterwarnings("ignore", category=DeprecationWarning)

import torch
from datasets import Dataset
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_ollama import ChatOllama
from ragas import evaluate
from ragas.metrics import answer_relevancy, context_precision, faithfulness
from ragas.run_config import RunConfig
from transformers import AutoModelForCausalLM, AutoTokenizer

from medirag import config
from medirag.graph import ask

HERE = Path(__file__).parent
METRICS = ["faithfulness", "answer_relevancy", "context_precision"]


def perplexity_scorer(model_name: str = "gpt2"):
    """Lower means more fluent to GPT-2. It says nothing about whether the text is true."""
    tokenizer = AutoTokenizer.from_pretrained(model_name)
    model = AutoModelForCausalLM.from_pretrained(model_name).eval()

    def score(text: str) -> float:
        inputs = tokenizer(text, return_tensors="pt", truncation=True, max_length=1024)
        with torch.no_grad():
            loss = model(**inputs, labels=inputs["input_ids"]).loss
        return math.exp(loss.item())

    return score


def answer_body(answer: str) -> str:
    """The statements only: citations, source list and disclaimer are not part of the answer."""
    lines = answer.split("\n\nSources:")[0].splitlines()
    return " ".join(line.removeprefix("• ").rsplit(" [", 1)[0] for line in lines)


def score(rows: dict) -> list[dict]:
    """RAGAS metrics and perplexity for rows of question, answer, contexts, ground_truth."""
    result = evaluate(
        Dataset.from_dict(rows),
        metrics=[faithfulness, answer_relevancy, context_precision],
        llm=ChatOllama(model=config.LLM_MODEL, temperature=0, num_ctx=8192),
        embeddings=HuggingFaceEmbeddings(model_name=config.EMBED_MODEL),
        run_config=RunConfig(max_workers=1, timeout=600),  # one local model, one job at a time
    )
    table = result.to_pandas()
    perplexity = perplexity_scorer()
    report = []
    for i, question in enumerate(rows["question"]):
        row = {"question": question, "answer": rows["answer"][i],
               "perplexity": round(perplexity(rows["answer"][i]), 2)}
        for name in METRICS:
            value = float(table[name].iloc[i])
            row[name] = None if math.isnan(value) else round(value, 3)
        report.append(row)
    return report


def main():
    cases = [json.loads(l) for l in (HERE / "questions.jsonl").read_text().splitlines() if l]
    cases = [c for c in cases if c["expect"] == "answer"]
    rows = {"question": [], "answer": [], "contexts": [], "ground_truth": []}
    refused = []
    for case in cases:
        result = ask(case["q"])
        if result["status"] != "answered":
            refused.append(case["q"])
            continue
        rows["question"].append(case["q"])
        rows["answer"].append(answer_body(result["answer"]))
        rows["contexts"].append([chunk.full_text for chunk, _ in result["hits"]])
        rows["ground_truth"].append(case["ground_truth"])

    report = score(rows)
    (HERE / "ragas_results.json").write_text(json.dumps(report, indent=2))

    print(f"\n{'faith':>6} {'relev':>6} {'ctxpr':>6} {'ppl':>8}  question")
    scores = [r["perplexity"] for r in report]
    for r in report:
        cells = " ".join("   n/a" if r[m] is None else f"{r[m]:6.2f}" for m in METRICS)
        print(f"{cells} {r['perplexity']:8.1f}  {r['question']}")
    print("\n=== Averages ===")
    for name in METRICS:
        values = [r[name] for r in report if r[name] is not None]
        mean = f"{sum(values) / len(values):.3f}" if values else "n/a"
        print(f"{name:<18} {mean}  ({len(values)}/{len(report)} scored)")
    print(f"{'perplexity (median)':<18} {sorted(scores)[len(scores) // 2]:.1f}")
    print(f"Answerable questions refused: {len(refused)}/{len(cases)} {refused or ''}")


if __name__ == "__main__":
    main()
