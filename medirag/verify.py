"""Checks every generated claim against its cited chunk. Anything unproven is dropped."""
import re

from medirag import config, models

NUMBER = re.compile(r"\d+(?:\.\d+)?")


def normalise(text: str) -> str:
    text = text.lower().replace("’", "'").replace("–", "-")
    return " ".join(text.split()).strip(" .\"'")


def numbers(text: str) -> set[str]:
    return set(NUMBER.findall(re.sub(r"(?<=\d),(?=\d{3})", "", text)))


def grounded(claim: dict, chunks: list) -> bool:
    """Deterministic checks: valid source, verbatim quote, no new numbers."""
    source, quote, statement = claim.get("source"), claim.get("quote", ""), claim.get("statement", "")
    if not isinstance(source, int) or not 1 <= source <= len(chunks):
        return False
    chunk = chunks[source - 1]
    text = chunk.full_text
    if len(normalise(quote)) < 15 or normalise(quote) not in normalise(text):
        return False
    return bool(statement.strip()) and numbers(statement) <= numbers(quote) | numbers(f"{chunk.title} {chunk.section}")


def requote(claim: dict, chunks: list) -> dict | None:
    """For a right number with the wrong quote: find the sentence in the same source that holds it."""
    source = claim.get("source")
    if not isinstance(source, int) or not 1 <= source <= len(chunks) or not numbers(claim.get("statement", "")):
        return None
    for sentence in re.split(r"(?<=[.!?])\s+", chunks[source - 1].text):
        candidate = {**claim, "quote": sentence, "requoted": True}
        if grounded(candidate, chunks):
            return candidate
    return None


def verify(claims: list[dict], chunks: list, entail=models.entailment) -> tuple[list[dict], int]:
    """Return (claims that survived, number dropped).

    A statement the NLI model cannot confirm is replaced by its verbatim quote,
    so the user only ever reads entailed wording or the source's own words.
    """
    candidates = [fixed for c in claims if (fixed := c if grounded(c, chunks) else requote(c, chunks))]
    kept, seen = [], set()
    if candidates:
        pairs = [(f"{chunks[c['source'] - 1].title} - {chunks[c['source'] - 1].section}. {c['quote']}",
                  c["statement"]) for c in candidates]
        for claim, score in zip(candidates, entail(pairs)):
            if score < config.MIN_ENTAILMENT:
                if claim.get("requoted"):  # we picked this quote, so it must prove the statement
                    continue
                claim = {**claim, "statement": claim["quote"].strip()}
            key = (claim["source"], normalise(claim["statement"]))
            if key not in seen:
                seen.add(key)
                kept.append(claim)
    return kept, len(claims) - len(kept)
