"""LangGraph pipeline: screen -> rewrite -> retrieve -> generate -> verify -> respond."""
from functools import lru_cache
from typing import TypedDict

from langgraph.graph import END, StateGraph

from medirag import config, emr, guards, llm, retriever, verify

DISCLAIMER = "General information only, not medical advice. Check with a doctor or pharmacist."
ABSTAIN = ("I couldn't find a reliable answer to that in my medical documents, so I won't guess. "
           "Please ask a doctor or pharmacist.")


class State(TypedDict, total=False):
    question: str
    mode: str         # "generate" (LLM + checks) or "extract" (no LLM)
    records: bool     # may this user see patient records?
    previous: str     # previous question from this chat, for follow-ups
    query: str
    hits: list
    claims: list
    rejected: int
    status: str       # answered | abstained | denied | emergency | crisis
    answer: str
    citations: list   # [{n, doc, title, section, quotes}]


def screen_node(state: State) -> State:
    blocked = guards.screen(state["question"])
    if blocked:
        return {"status": blocked[0], "answer": blocked[1], "citations": []}
    mrns = emr.find_mrns(state["question"], state.get("previous", ""))
    if mrns:  # patient records never go through search or the LLM
        return emr.lookup(state["question"], mrns, state.get("records", False))
    return {"query": state["question"]}


def extract_node(state: State) -> State:
    """Quote the best section as it stands: no generation, so nothing can be made up."""
    chunk, score = state["hits"][0]
    if score < config.MIN_EXTRACT_SCORE:
        return {"claims": []}
    return {"claims": [{"source": 1, "quote": chunk.text, "statement": chunk.text}]}


def rewrite_node(state: State) -> State:
    if not state.get("previous"):
        return {}
    return {"query": llm.rewrite(state["question"], state["previous"])}


def retrieve_node(state: State) -> State:
    return {"hits": retriever.retrieve(state["query"])}


def generate_node(state: State) -> State:
    chunks = [chunk for chunk, _ in state["hits"]]
    out = llm.extract_claims(state["query"], chunks)
    return {"claims": out.get("claims", []) if out.get("answerable") else []}


def verify_node(state: State) -> State:
    claims, rejected = verify.verify(state["claims"], [chunk for chunk, _ in state["hits"]])
    return {"claims": claims, "rejected": rejected}


def respond_node(state: State) -> State:
    """The reply is assembled from verified claims only; no free LLM text reaches the user."""
    if not state.get("claims"):
        return {"status": "abstained", "answer": ABSTAIN, "citations": []}
    chunks = [chunk for chunk, _ in state["hits"]]
    numbering, citations, lines = {}, [], []
    for claim in state["claims"]:
        source = claim["source"]
        if source not in numbering:
            numbering[source] = len(numbering) + 1
            chunk = chunks[source - 1]
            citations.append({"n": numbering[source], "doc": chunk.doc, "title": chunk.title,
                              "section": chunk.section, "quotes": []})
        citations[numbering[source] - 1]["quotes"].append(claim["quote"].strip())
        lines.append(f"• {claim['statement'].strip()} [{numbering[source]}]")
    sources = "\n".join(f"[{c['n']}] {c['title']} › {c['section']} ({c['doc']})" for c in citations)
    answer = "\n".join(lines) + f"\n\nSources:\n{sources}\n\n{DISCLAIMER}"
    return {"status": "answered", "answer": answer, "citations": citations}


def relevant(state: State) -> str:
    hits = state["hits"]
    if not hits or hits[0][1] < config.MIN_RERANK_SCORE:
        return "respond"
    return "extract" if state.get("mode") == "extract" else "generate"


@lru_cache(maxsize=1)
def build():
    g = StateGraph(State)
    for name, node in [("screen", screen_node), ("rewrite", rewrite_node), ("retrieve", retrieve_node),
                       ("generate", generate_node), ("extract", extract_node),
                       ("verify", verify_node), ("respond", respond_node)]:
        g.add_node(name, node)
    g.set_entry_point("screen")
    g.add_conditional_edges("screen", lambda s: END if s.get("status") else "rewrite", [END, "rewrite"])
    g.add_edge("rewrite", "retrieve")
    g.add_conditional_edges("retrieve", relevant, ["generate", "extract", "respond"])
    g.add_edge("extract", "respond")
    g.add_edge("generate", "verify")
    g.add_edge("verify", "respond")
    g.add_edge("respond", END)
    return g.compile()


def ask(question: str, previous: str = "", records: bool = False, mode: str = None) -> State:
    return build().invoke({"question": question, "previous": previous, "records": records,
                           "mode": mode or config.ANSWER_MODE})
