# Medi-Rag

A Telegram bot that answers medical questions **only** from local documents, cites every statement, and refuses when it isn't sure. Everything runs locally: Ollama, sentence-transformers, SQLite.

> The documents in `data/` are **sample data, not clinically reviewed**. The clinic is fictional. Do not use this for real medical decisions.

## How a question is handled

| Step | What it does |
|---|---|
| 1. Screen | Keyword rules catch emergencies and self-harm and reply at once, with no model involved |
| 2. Rewrite | A follow-up ("what are its side effects?") becomes a standalone question |
| 3. Retrieve | sqlite-vec + FTS5 BM25, merged with reciprocal rank fusion, reranked by a cross-encoder. How many results are kept is set per question, at the biggest drop in score |
| 4. Relevance gate | If nothing is relevant enough, the LLM is not called |
| 5. Extract | `qwen2.5` returns JSON claims, each with a source and a quote (temperature 0) |
| 6. Verify | The quote must appear verbatim in the source and the statement may not add numbers. An NLI model checks the statement follows from the quote; if not, the quote is shown instead |
| 7. Respond | The reply is built only from surviving claims, with citations. If there are none, the bot abstains |

These steps reduce hallucination; they do not eliminate it. The checks confirm that a statement matches its source, not that the source is right, that it fully answers the question, or that nothing important was left out.

## Setup

```bash
uv venv --python 3.11 .venv && source .venv/bin/activate
uv pip install -r requirements.txt
brew install ollama
ollama serve              # in another terminal
ollama pull qwen2.5:latest
cp .env.example .env      # add the token from @BotFather
python ingest.py          # after editing data/: indexes only what changed
python bot.py             # or: python cli.py
```

The first run downloads the embedding, reranker and NLI models from Hugging Face.

Bot commands: `/start`, `/help`, `/ask`, `/sources` (exact quoted text), `/clear`.

## Patient records

`data/emr/patients.json` holds 28 **synthetic** patients. A question containing an MRN is answered by copying fields from that one record, with no search and no LLM. In Telegram, only IDs listed in `RECORD_USERS` in `.env` can read them (send `/whoami` to get yours). `cli.py` allows access.

Do not put real patient data in this project: messages pass through Telegram, and there is no encryption, audit log or consent handling.

## Versions and reports

```bash
python -m eval.report       # all versions, writes test/reports/ and performance_report.pdf
```

## Testing

```bash
python -m pytest            # safety rules and verifier, no LLM needed
python -m eval.evaluate     # end to end on eval/questions.jsonl
python -m eval.ragas_eval   # RAGAS + GPT-2 perplexity, saved to eval/ragas_results.json
python -m eval.retrieval_eval   # check how many chunks each question keeps
```

The evaluation reports retrieval hit rate, expected facts, cited section, and how often the bot answered when it should have refused. The question set is small and was used while building, so treat the score as a regression check, not as accuracy on real users.

## Known limits

- Emergency detection is English keyword matching and will miss phrasings.
- Misspelled drug names may be refused.
- Questions needing two facts combined (such as taking two medicines together) are refused unless a document states it.
- Chat context is one previous question, held in memory and lost on restart. Question text is not logged, but messages do pass through Telegram's servers.
