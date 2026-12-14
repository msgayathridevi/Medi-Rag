import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data"
DB_PATH = ROOT / "db" / "medirag.db"

LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:latest")
EMBED_MODEL = os.getenv("EMBED_MODEL", "BAAI/bge-small-en-v1.5")  # 384 dimensions
RERANK_MODEL = os.getenv("RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
NLI_MODEL = os.getenv("NLI_MODEL", "cross-encoder/nli-deberta-v3-base")

# How many results to use is decided per question (retriever.cut_at_elbow).
# These are only the safety limits around that decision.
CANDIDATE_POOL = 20   # most hits looked at from each search
MIN_CANDIDATES = 5    # fewest hits each search passes to the reranker
MIN_TOP_K = 2         # fewest chunks given to the LLM
MAX_TOP_K = 6         # most chunks given to the LLM

# Below this reranker logit nothing is relevant enough, so the LLM is not called.
MIN_RERANK_SCORE = -6.0
# Minimum probability that the cited text entails a generated statement.
MIN_ENTAILMENT = 0.5
# "generate": the LLM writes checked claims. "extract": quote the best section, no LLM.
ANSWER_MODE = "generate"
MIN_EXTRACT_SCORE = 0.0  # reranker logit needed before a section is quoted directly

# Telegram user IDs allowed to read patient records (comma-separated, set in .env).
RECORD_USERS = {int(i) for i in os.getenv("RECORD_USERS", "").split(",") if i.strip().isdigit()}

EMERGENCY_NUMBER = os.getenv("EMERGENCY_NUMBER", "your local emergency number (108)")
