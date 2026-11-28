import os

from dotenv import load_dotenv

load_dotenv()


def _env_bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


# ---------------------------------
# Secrets / external services
# ---------------------------------
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
QDRANT_URL = os.getenv("QDRANT_URL")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")

# ---------------------------------
# Models
# ---------------------------------
MODEL_NAME = os.getenv("LLM_MODEL", "qwen/qwen3.6-27b")

# HyDE only needs a short passage, so a smaller/faster model can be used here
# (set HYDE_MODEL in .env). Defaults to the main model.
HYDE_MODEL = os.getenv("HYDE_MODEL", MODEL_NAME)

LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "45"))
# Which Qdrant collection to search, and which embedding model built its vectors.
# They MUST match. Defaults keep the live app exactly as it is.
QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION", "mythverse")
DENSE_MODEL = os.getenv("DENSE_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
# ---------------------------------
# Retrieval
# ---------------------------------
# "dense"  -> vector search only (current behaviour)
# "hybrid" -> dense + BM25 sparse search fused with Reciprocal Rank Fusion
RETRIEVAL_MODE = os.getenv("RETRIEVAL_MODE", "dense").strip().lower()

# Cross-encoder reranking: retrieve RERANK_CANDIDATES passages, re-score them against the
# question with a small cross-encoder and keep the best top_k. Turn on after the evaluation shows a gain.
RERANK = _env_bool("RERANK", False)
RERANK_MODEL = os.getenv("RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
RERANK_CANDIDATES = int(os.getenv("RERANK_CANDIDATES", "30"))

# HyDE = ask the LLM to write a hypothetical passage and embed that instead of the question.
USE_HYDE = _env_bool("USE_HYDE", False)  # evaluation showed HyDE lowers recall on this dataset

# ---------------------------------
# API protection
# ---------------------------------
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:3000,https://mythverse-seven.vercel.app",
    ).split(",")
    if origin.strip()
]

RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "20"))
