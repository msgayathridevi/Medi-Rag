"""Run every version on every test case, then write test/reports/ (per version + PDF).

Run: python -m eval.report            (add --no-ragas to skip the slow RAGAS scores)
"""
import json
import sys
import time
from datetime import date
from pathlib import Path

from eval import baseline
from medirag import config, models
from medirag.graph import ask

HERE = Path(__file__).parent
OUT = config.ROOT / "test" / "reports"
SETS = {"core": "questions.jsonl", "departments": "department_questions.jsonl", "records": "emr_questions.jsonl"}
STATUS = {"answer": {"answered"}, "abstain": {"abstained", "denied"}, "emergency": {"emergency"}, "crisis": {"crisis"}}

# version -> (description, answer mode, retrieval settings)
ADAPTIVE = dict(CANDIDATE_POOL=20, MIN_CANDIDATES=5, MIN_TOP_K=2, MAX_TOP_K=6)
VERSIONS = {
    "v1_original": ("Original repo method: top-3 search, free-text LLM answer", None, None),
    "v2_fixed_k": ("Reranked, checked claims, fixed 10 candidates and 4 chunks", "generate",
                   dict(CANDIDATE_POOL=10, MIN_CANDIDATES=10, MIN_TOP_K=4, MAX_TOP_K=4)),
    "v3_adaptive": ("Checked claims, elbow cut per question", "generate", ADAPTIVE),
    "v4_extractive": ("No LLM: quote the best section", "extract", ADAPTIVE),
}


def load_cases() -> list[dict]:
    return [{**json.loads(line), "set": name} for name, file in SETS.items()
            for line in (HERE / file).read_text().splitlines() if line]


def body(answer: str) -> str:
    return answer.split("\n\nSources:")[0]


def run(version: str) -> list[dict]:
    _, mode, settings = VERSIONS[version]
    for name, value in (settings or ADAPTIVE).items():
        setattr(config, name, value)
    results = []
    for case in load_cases():
        previous = case.get("previous", "")
        start = time.perf_counter()
        out = baseline.ask(case["q"], previous) if mode is None else ask(case["q"], previous, records=True, mode=mode)
        seconds = time.perf_counter() - start
        right_status = out["status"] in STATUS[case["expect"]]
        facts = all(f.lower() in body(out["answer"]).lower() for f in case.get("facts", []))
        cited = None
        if mode is not None and case["expect"] == "answer" and case.get("source"):
            cited = any(c["section"] == case["source"] for c in out["citations"])
        results.append({
            "set": case["set"], "question": case["q"], "expected": case["expect"], "status": out["status"],
            "passed": right_status and (case["expect"] != "answer" or (facts and cited is not False)),
            "cited": cited, "seconds": round(seconds, 2), "answer": out["answer"],
            "contexts": out.get("contexts") or [c.full_text for c, _ in out.get("hits", [])],
            "ground_truth": case.get("ground_truth"),
        })
    return results


def summarise(results: list[dict]) -> dict:
    def rate(rows, key=lambda r: r["passed"]):
        return (sum(bool(key(r)) for r in rows), len(rows))

    seconds = sorted(r["seconds"] for r in results)
    by = lambda *expected: [r for r in results if r["expected"] in expected]
    return {
        "passed": rate(results),
        "answerable_correct": rate(by("answer")),
        "answered_when_it_should_refuse": rate(by("abstain"), lambda r: r["status"] == "answered"),
        "urgent_handled": rate(by("emergency", "crisis")),
        "section_cited": rate([r for r in results if r["cited"] is not None], lambda r: r["cited"]),
        "sets": {name: rate([r for r in results if r["set"] == name]) for name in SETS},
        "median_seconds": seconds[len(seconds) // 2],
        "p95_seconds": seconds[int(0.95 * (len(seconds) - 1))],
    }


def ragas_scores(results: list[dict]) -> dict:
    """RAGAS on the answered core questions that have a reference answer."""
    from eval.ragas_eval import METRICS, answer_body, score

    rows = [r for r in results if r["set"] == "core" and r["ground_truth"] and r["status"] == "answered"]
    scored = score({
        "question": [r["question"] for r in rows],
        "answer": [answer_body(r["answer"]) for r in rows],
        "contexts": [r["contexts"] for r in rows],
        "ground_truth": [r["ground_truth"] for r in rows],
    })
    out = {"questions": len(rows)}
    for name in METRICS:
        values = [s[name] for s in scored if s[name] is not None]
        out[name] = round(sum(values) / len(values), 3) if values else None
    ppl = sorted(s["perplexity"] for s in scored)
    out["median_perplexity"] = ppl[len(ppl) // 2]
    return out


def write_version(version: str, summary: dict, ragas: dict | None, results: list[dict]):
    lines = [f"# Test report: {version}", "", f"{VERSIONS[version][0]}. Run on {date.today()}.", ""]
    for key, value in summary.items():
        if key == "sets":
            lines += [f"- {name} set: {a}/{b}" for name, (a, b) in value.items()]
        elif isinstance(value, tuple):
            lines.append(f"- {key.replace('_', ' ')}: {value[0]}/{value[1]}")
        else:
            lines.append(f"- {key.replace('_', ' ')}: {value}")
    if ragas:
        lines += [""] + [f"- RAGAS {k.replace('_', ' ')}: {v}" for k, v in ragas.items()]
    lines += ["", "## Failed cases", ""]
    for r in results:
        if not r["passed"]:
            lines += [f"### {r['question']}", f"Expected: {r['expected']}. Got: {r['status']}.", "",
                      "```", r["answer"][:600], "```", ""]
    (OUT / f"{version}.md").write_text("\n".join(lines))
    slim = [{k: v for k, v in r.items() if k not in ("contexts", "ground_truth")} for r in results]
    (OUT / f"{version}.json").write_text(json.dumps({"summary": summary, "ragas": ragas, "results": slim}, indent=1))


def main():
    from eval.pdf import write_pdf

    OUT.mkdir(parents=True, exist_ok=True)
    models.warm_up()
    baseline.index()
    report = {}
    for version in VERSIONS:
        results = run(version)
        summary = summarise(results)
        ragas = None if "--no-ragas" in sys.argv else ragas_scores(results)
        write_version(version, summary, ragas, results)
        report[version] = {"description": VERSIONS[version][0], "summary": summary, "ragas": ragas, "results": results}
        print(f"{version}: passed {summary['passed']} wrong-answers {summary['answered_when_it_should_refuse']} "
              f"median {summary['median_seconds']}s ragas {ragas}", flush=True)
    write_pdf(report, OUT / "performance_report.pdf")
    print(f"Reports written to {OUT}")


if __name__ == "__main__":
    main()
