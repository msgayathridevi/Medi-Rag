"""Version 1: the method of the original RAG_Bot_Telegram project, run on the same documents.

400-character chunks, MiniLM vector top 3 plus whitespace BM25 top 3, concatenated and cut to 3,
then a free-text prompt. Patient records are indexed as ordinary text.
"""
from functools import lru_cache

import numpy as np
import ollama
from langchain_text_splitters import RecursiveCharacterTextSplitter
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

from medirag import config, emr

PROMPT = """
        Use ONLY the provided context.

        If the answer exists in the context,
        answer briefly and directly.

        If it does not exist, say:
        I couldn't find that information.

        Context:
        {context}

        Question:
        {question}

        Answer:
        """


@lru_cache(maxsize=1)
def index():
    splitter = RecursiveCharacterTextSplitter(chunk_size=400, chunk_overlap=50)
    texts = [p.read_text() for p in sorted(config.DATA_DIR.glob("*.md"))]
    texts += ["\n".join(f"{k}: {v}" for k, v in record.items()) for record in emr.load().values()]
    chunks = [c for text in texts for c in splitter.split_text(text)]
    model = SentenceTransformer("all-MiniLM-L6-v2")
    return chunks, model, model.encode(chunks, normalize_embeddings=True), BM25Okapi([c.split() for c in chunks])


def ask(question: str, previous: str = "") -> dict:
    chunks, model, vectors, bm25 = index()
    dense = np.argsort(-(vectors @ model.encode(question, normalize_embeddings=True)))[:3]
    sparse = np.argsort(-bm25.get_scores(question.split()), kind="stable")[:3]
    docs = list(dict.fromkeys(chunks[i] for i in [*dense, *sparse]))[:3]
    answer = ollama.chat(model=config.LLM_MODEL, options={"temperature": 0, "seed": 0},
                         messages=[{"role": "user", "content": PROMPT.format(context="\n\n".join(docs), question=question)}]
                         )["message"]["content"]
    refused = "couldn't find" in answer.lower()
    return {"status": "abstained" if refused else "answered", "answer": answer, "citations": [], "contexts": docs}
