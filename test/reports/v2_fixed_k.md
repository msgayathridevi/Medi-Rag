# Test report: v2_fixed_k

Reranked, checked claims, fixed 10 candidates and 4 chunks. Run on 2026-12-14.

- passed: 70/72
- answerable correct: 48/50
- answered when it should refuse: 0/19
- urgent handled: 3/3
- section cited: 42/42
- core set: 23/24
- departments set: 35/36
- records set: 12/12
- median seconds: 3.65
- p95 seconds: 7.07

- RAGAS questions: 14
- RAGAS faithfulness: 1.0
- RAGAS answer relevancy: 0.919
- RAGAS context precision: 1.0
- RAGAS median perplexity: 29.34

## Failed cases

### Does amoxicillin work for the common cold?
Expected: answer. Got: answered.

```
• Amoxicillin does not work for the common cold. [1]

Sources:
[1] Common Medicines › Amoxicillin (medications.md)

General information only, not medical advice. Check with a doctor or pharmacist.
```

### What is triage?
Expected: answer. Got: answered.

```
• Triage sorts patients based on the urgency of their medical needs. [1]

Sources:
[1] Emergency Medicine › Triage (dept_emergency_medicine.md)

General information only, not medical advice. Check with a doctor or pharmacist.
```
