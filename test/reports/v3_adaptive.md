# Test report: v3_adaptive

Checked claims, elbow cut per question. Run on 2026-12-14.

- passed: 69/72
- answerable correct: 47/50
- answered when it should refuse: 0/19
- urgent handled: 3/3
- section cited: 41/42
- core set: 23/24
- departments set: 34/36
- records set: 12/12
- median seconds: 3.84
- p95 seconds: 6.42

- RAGAS questions: 14
- RAGAS faithfulness: 1.0
- RAGAS answer relevancy: 0.923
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

### Which test uses ultrasound to show how the heart pumps?
Expected: answer. Got: answered.

```
• Ultrasound uses sound waves and is commonly used in pregnancy. [1]

Sources:
[1] Radiology › Ultrasound (dept_radiology.md)

General information only, not medical advice. Check with a doctor or pharmacist.
```

### What is triage?
Expected: answer. Got: answered.

```
• Triage sorts patients based on the urgency of their need for care. [1]

Sources:
[1] Emergency Medicine › Triage (dept_emergency_medicine.md)

General information only, not medical advice. Check with a doctor or pharmacist.
```
