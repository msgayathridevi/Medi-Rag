"""Patient record lookup. No model is involved: fields are copied from one record, chosen by MRN.

All records in data/emr are synthetic. Looking up by exact MRN means one patient's details
can never appear in an answer about another.
"""
import json
import re

from medirag import config

RECORDS_PATH = config.DATA_DIR / "emr" / "patients.json"
MRN = re.compile(r"\bMRN[- ]?(\d{4})\b", re.IGNORECASE)
REFERS_BACK = re.compile(r"\b(his|her|their|this patient|that patient|the patient)\b", re.IGNORECASE)
ADVICE = re.compile(r"\b(should|can|could|may|safe|recommend\w*|compare)\b", re.IGNORECASE)
FIELDS = {
    "allergies": r"allerg", "diagnoses": r"diagnos|condition|problem", "medications": r"medication|medicine|drugs?\b|taking|prescri",
    "vitals": r"vital|blood pressure|\bbp\b|pulse|temperature|spo2|oxygen", "labs": r"\blabs?\b|lab result|haemoglobin|glucose|creatinine",
    "blood_group": r"blood group|blood type", "immunisations": r"immuni|vaccin", "last_visit": r"last visit|recent visit",
    "follow_up": r"follow[- ]?up|next review", "age": r"\bage\b|how old", "department": r"department",
}
SUMMARY = re.compile(r"summary|summari[sz]e|full record|overview", re.IGNORECASE)


def load() -> dict[str, dict]:
    if not RECORDS_PATH.exists():
        return {}
    return {r["mrn"]: r for r in json.loads(RECORDS_PATH.read_text())}


def find_mrns(question: str, previous: str = "") -> list[str]:
    mrns = sorted({f"MRN{n}" for n in MRN.findall(question)})
    if not mrns and REFERS_BACK.search(question):
        mrns = sorted({f"MRN{n}" for n in MRN.findall(previous)})
    return mrns


def lookup(question: str, mrns: list[str], allowed: bool) -> dict:
    """Return a finished pipeline result for a question about patient records."""
    def reply(status, text, citations=()):
        return {"status": status, "answer": text, "citations": list(citations), "query": f"{question} ({' '.join(mrns)})"}

    if not allowed:
        return reply("denied", "You are not authorised to view patient records.")
    if len(mrns) != 1:
        return reply("abstained", "Please ask about one patient at a time.")
    record = load().get(mrns[0])
    if not record:
        return reply("abstained", f"No record found for {mrns[0]}.")
    if ADVICE.search(question):
        return reply("abstained", "I only report what is written in a record. Clinical decisions need a clinician.")
    wanted = list(FIELDS) if SUMMARY.search(question) else [
        name for name, pattern in FIELDS.items() if re.search(pattern, question, re.IGNORECASE)]
    if not wanted:
        return reply("abstained", "I couldn't match that to a field in the record. Ask about: "
                     + ", ".join(name.replace("_", " ") for name in FIELDS) + ".")
    lines = [f"{name.replace('_', ' ').capitalize()}: {record[name]}" for name in wanted]
    citation = {"n": 1, "doc": "patients.json", "title": f"Record {record['mrn']}", "section": ", ".join(wanted),
                "quotes": lines}
    head = f"{record['mrn']} - {record['name']} ({record['age']}, {record['sex']})"
    return reply("answered", head + "\n" + "\n".join(f"• {line} [1]" for line in lines)
                 + f"\n\nSources:\n[1] {citation['title']} (synthetic data)", [citation])
