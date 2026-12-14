"""End-to-end evaluation on eval/questions.jsonl. Run: python -m eval.evaluate"""
import json
import time
from pathlib import Path

from medirag.graph import ask

CASES = [json.loads(line) for line in (Path(__file__).parent / "questions.jsonl").read_text().splitlines() if line]


def main():
    status_of = {"answer": "answered", "abstain": "abstained", "emergency": "emergency", "crisis": "crisis"}
    passed, hits, retrieval, facts, cited, rejected, seconds, failures = 0, 0, 0, 0, 0, 0, [], []
    for case in CASES:
        start = time.perf_counter()
        result = ask(case["q"])
        seconds.append(time.perf_counter() - start)
        rejected += result.get("rejected", 0)
        ok = result["status"] == status_of[case["expect"]]
        if case["expect"] == "answer":
            retrieval += 1
            hits += any(c.section == case["source"] for c, _ in result.get("hits", []))
            has_facts = all(f.lower() in result["answer"].split("\n\nSources:")[0].lower() for f in case["facts"])
            right_source = any(c["section"] == case["source"] for c in result["citations"])
            facts += has_facts
            cited += right_source
            ok = ok and has_facts and right_source
        passed += ok
        if not ok:
            failures.append((case, result))
        print(f"{'PASS' if ok else 'FAIL'}  {result['status']:<10} {case['q']}")

    n_abstain = sum(c["expect"] == "abstain" for c in CASES)
    wrong_answers = sum(c["expect"] == "abstain" and r["status"] == "answered" for c, r in failures)
    print(f"\nPassed:                       {passed}/{len(CASES)}")
    print(f"Retrieval hit rate:           {hits}/{retrieval}")
    print(f"Expected fact in answer:      {facts}/{retrieval}")
    print(f"Expected section cited:       {cited}/{retrieval}")
    print(f"Answered when it should not:  {wrong_answers}/{n_abstain}")
    print(f"Claims rejected by verifier:  {rejected}")
    print(f"Median seconds per question:  {sorted(seconds)[len(seconds) // 2]:.1f}")
    for case, result in failures:
        print(f"\n--- {case['q']} (expected {case['expect']})\n{result['answer']}")


if __name__ == "__main__":
    main()
