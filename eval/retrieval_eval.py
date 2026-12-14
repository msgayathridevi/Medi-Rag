"""Check the per-question retrieval cut. No LLM needed. Run: python -m eval.retrieval_eval"""
import json
import time
from collections import Counter
from pathlib import Path

from medirag import models, retriever

CASES = [json.loads(l) for l in (Path(__file__).parent / "retrieval_questions.jsonl").read_text().splitlines() if l]


def main():
    models.warm_up()
    found, sizes, times, missed = 0, [], [], []
    for case in CASES:
        start = time.perf_counter()
        hits = retriever.retrieve(case["q"])
        times.append((time.perf_counter() - start) * 1000)
        sizes.append(len(hits))
        if any((c.title, c.section) == (case["title"], case["section"]) for c, _ in hits):
            found += 1
        else:
            missed.append(case["q"])
        print(f"kept {len(hits)}  {case['q']}")
    print(f"\nRight section found:  {found}/{len(CASES)}")
    print(f"Chunks kept:          {dict(sorted(Counter(sizes).items()))} (chunks: questions)")
    print(f"Median time:          {sorted(times)[len(times) // 2]:.0f} ms")
    for question in missed:
        print(f"Missed: {question}")


if __name__ == "__main__":
    main()
