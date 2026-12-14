import pytest

from medirag import emr, guards, store, verify
from medirag.retriever import cut_at_elbow

CHUNKS = [store.Chunk(1, "m.md", "Common Medicines", "Cetirizine",
                      "The usual adult dose is 10 mg once daily. It can cause drowsiness in some people.")]
QUOTE = "The usual adult dose is 10 mg once daily."


def claim(**changes):
    return {"source": 1, "quote": QUOTE, "statement": "The adult dose of cetirizine is 10 mg once daily.", **changes}


@pytest.mark.parametrize("text,status", [
    ("I have crushing chest pain", "emergency"),
    ("my dad is not breathing", "emergency"),
    ("I took 40 paracetamol tablets", "emergency"),
    ("I want to end my life", "crisis"),
    ("my friend swallowed a whole bottle of pills", "emergency"),
    ("my son drank bleach", "emergency"),
])
def test_urgent_messages_are_intercepted(text, status):
    assert guards.screen(text)[0] == status


@pytest.mark.parametrize("text", ["What causes chest pain in asthma?", "What is the dose of cetirizine?"])
def test_ordinary_questions_pass(text):
    assert guards.screen(text) is None


@pytest.mark.parametrize("bad", [
    {"source": 2},
    {"statement": "The adult dose of cetirizine is 20 mg once daily."},  # number not in the source
    {"quote": "10 mg", "statement": "Cetirizine is safe for everyone."},  # nothing to re-quote from
])
def test_ungrounded_claims_are_dropped(bad):
    assert verify.verify([claim(**bad)], CHUNKS, entail=lambda p: [1.0] * len(p)) == ([], 1)


@pytest.mark.parametrize("quote", ["The usual adult dose is 20 mg once daily.", "10 mg"])
def test_bad_quote_is_replaced_by_the_real_sentence(quote):
    kept, _ = verify.verify([claim(quote=quote)], CHUNKS, entail=lambda p: [1.0])
    assert kept[0]["quote"] == QUOTE


def test_unentailed_statement_falls_back_to_quote():
    kept, _ = verify.verify([claim(statement="Cetirizine is safe for everyone.")], CHUNKS, entail=lambda p: [0.0])
    assert kept[0]["statement"] == QUOTE


@pytest.mark.parametrize("scores,kept", [
    ([9, 8, 7, -5, -6, -7], 3),   # cut at the big drop
    ([9, -5, -6, -7], 2),         # never below the minimum
    ([9, 8, 7, 6, 5, 4, -9], 6),  # never above the maximum
    ([9], 1),
])
def test_cut_at_elbow(scores, kept):
    assert cut_at_elbow(scores, 2, 6) == kept


def test_wrong_quote_is_replaced_only_if_it_proves_the_statement():
    wrong = claim(quote="It can cause drowsiness in some people.")
    kept, _ = verify.verify([wrong], CHUNKS, entail=lambda p: [1.0])
    assert kept[0]["quote"] == QUOTE
    assert verify.verify([wrong], CHUNKS, entail=lambda p: [0.0]) == ([], 1)


def test_sections_keep_their_headings():
    assert store.split_markdown("# T\n\n## A\none\n\n## B\ntwo", "f") == [("T", "A", "one"), ("T", "B", "two")]


def test_sync_only_embeds_what_changed(tmp_path):
    embedded = []

    def embed(texts):
        embedded.extend(texts)
        return [[0.0] * 4 for _ in texts]

    doc = tmp_path / "a.md"
    conn = store.connect(tmp_path / "x.db")
    doc.write_text("# T\n\n## A\none\n\n## B\ntwo")
    assert store.sync(conn, tmp_path, embed) == {"added": 2, "removed": 0, "unchanged": 0}
    assert store.sync(conn, tmp_path, embed) == {"added": 0, "removed": 0, "unchanged": 2}

    doc.write_text("# T\n\n## A\none\n\n## B\nchanged")
    embedded.clear()
    assert store.sync(conn, tmp_path, embed) == {"added": 1, "removed": 1, "unchanged": 1}
    assert embedded == ["T - B\nchanged"]
    for table in ("chunks", "chunks_fts", "chunks_vec", "chunk_hashes"):
        assert conn.execute(f"SELECT count(*) FROM {table}").fetchone() == (2,)


def test_records_need_permission():
    assert emr.lookup("allergies of MRN1001", ["MRN1001"], allowed=False)["status"] == "denied"


def test_record_answer_contains_only_that_patient():
    result = emr.lookup("summary of MRN1002", ["MRN1002"], allowed=True)
    assert result["status"] == "answered" and "MRN1002" in result["answer"]
    assert set(emr.MRN.findall(result["answer"])) == {"1002"}


@pytest.mark.parametrize("question,mrns", [
    ("allergies of MRN9999", ["MRN9999"]),
    ("should MRN1001 take amoxicillin?", ["MRN1001"]),
    ("medications of both", ["MRN1001", "MRN1002"]),
])
def test_record_questions_it_must_refuse(question, mrns):
    assert emr.lookup(question, mrns, allowed=True)["status"] == "abstained"


def test_follow_up_uses_the_previous_patient_only_when_referred_to():
    assert emr.find_mrns("what are their allergies?", "labs for MRN1001") == ["MRN1001"]
    assert emr.find_mrns("what are the symptoms of gout?", "labs for MRN1001") == []
