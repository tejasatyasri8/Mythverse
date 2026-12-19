# Spec 02: Production Hybrid Retrieval (BM25 + Dense + RRF) & ONNX Cross-Encoder Reranking

## 1. Objective
Upgrade `book_retriever.py` so that **Hybrid Search (BM25 + Dense via Reciprocal Rank Fusion)** and **Cross-Encoder Reranking** run cleanly in production and Docker with **zero PyTorch dependency** (using `fastembed` ONNX `TextCrossEncoder`), and refactor the Qdrant client to use lazy initialization / dependency injection for clean testing.

## 2. Why This Matters
- Right now in `backend/app/config.py`, `RETRIEVAL_MODE` defaults to `"dense"` and `RERANK` defaults to `False`.
- Worse, `get_reranker()` in `book_retriever.py` imports `from sentence_transformers import CrossEncoder`, which requires `torch` (~2 GB+) and is **not** in `requirements.txt` — meaning reranking crashes in production!
- Switching to `fastembed`'s `TextCrossEncoder` (ONNX Runtime) runs the exact same class of model (`Xenova/ms-marco-MiniLM-L-6-v2`) using ~100 MB RAM on CPU with no PyTorch.
- Also, `book_retriever.py` currently creates `client = QdrantClient(...)` at module import time, which makes unit/integration testing awkward if `QDRANT_URL` is unset.

## 3. Concepts to Learn First
- **Hybrid Queries & Reciprocal Rank Fusion (RRF):** [Qdrant — Hybrid Queries](https://qdrant.tech/documentation/concepts/hybrid-queries/)
- **Bi-Encoder vs. Cross-Encoder Reranking:** [SBERT — Retrieve & Re-Rank](https://www.sbert.net/examples/applications/retrieve_rerank/README.html)
- **FastEmbed ONNX Reranker:** [FastEmbed — Reranking with FastEmbed](https://qdrant.github.io/fastembed/examples/Reranking_with_FastEmbed/)

## 4. Files to Modify / Create
- **Modify:** `backend/app/config.py` — Set production defaults: `RETRIEVAL_MODE = "hybrid"`, `RERANK = True`, `RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"`, `RERANK_CANDIDATES = 25`.
- **Modify:** `backend/app/retriever/book_retriever.py`:
  - Replace eager module-level `client = QdrantClient(...)` with lazy `get_qdrant_client()` (plus optional `qdrant_client` parameter on `search_book()` for clean test injection).
  - Replace `sentence_transformers.CrossEncoder` with `fastembed.rerank.cross_encoder.TextCrossEncoder`.
  - Keep graceful fallback: if hybrid fails, fall back to dense; if reranking fails, keep fused RRF order.
  - Attach `rerank_score` (and preserve `retrieval_mode` info) cleanly in returned results.
- **Modify:** `backend/.env.example` — Update default values and comments for `RETRIEVAL_MODE=hybrid`, `RERANK=true`, `RERANK_MODEL=Xenova/ms-marco-MiniLM-L-6-v2`.
- **Modify:** `backend/requirements.txt` — Ensure `fastembed>=0.5.0` (which includes `TextCrossEncoder`). Check if `fastembed` version supports `TextCrossEncoder` and pin minimum version accordingly (e.g., `fastembed>=0.6.0`).
- **Create:** `backend/tests/test_retriever.py` — Unit tests using a fake/mocked Qdrant client & fake reranker verifying:
  - Hybrid search calls Qdrant `query_points` with both `dense` and `sparse` prefetches and `Fusion.RRF`.
  - Hybrid failure gracefully falls back to dense search.
  - Cross-encoder reranker reorders candidates accurately and gracefully falls back on exception.
  - `get_qdrant_client()` is lazy (importing `book_retriever` never opens a network connection).

## 5. Detailed Requirements

### 5.1 ONNX Cross-Encoder Reranker (`book_retriever.py`)
```python
def get_reranker():
    """ONNX cross-encoder via fastembed (no PyTorch required)."""
    global _reranker
    if _reranker is None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        logger.info("Loading ONNX cross-encoder reranker %s...", RERANK_MODEL)
        _reranker = TextCrossEncoder(model_name=RERANK_MODEL)
    return _reranker
```
In `_rerank(query: str, results: list[dict]) -> list[dict]`:
- Pass `documents = [r["text"] for r in head]` to `list(get_reranker().rerank(query, documents))`.
- Use `rerank_by_scores(head, scores)` to reorder `head` and update each item's `"score"` to the float rerank score (while keeping `"rrf_score"` optional or in metadata if desired).
- Ensure `evaluation/rag_evaluation.py` continues to work seamlessly with the updated `search_book()` signature.

### 5.2 Lazy Qdrant Client
```python
_qdrant_client: QdrantClient | None = None

def get_qdrant_client() -> QdrantClient:
    global _qdrant_client
    if _qdrant_client is None:
        _qdrant_client = QdrantClient(
            url=QDRANT_URL,
            api_key=QDRANT_API_KEY or None,
            timeout=60,
        )
    return _qdrant_client
```
Note: `api_key=QDRANT_API_KEY or None` is important because local Docker Qdrant (Spec 06) runs without an API key!

### 5.3 Default Retrieval Configuration (`config.py`)
- `RETRIEVAL_MODE = os.getenv("RETRIEVAL_MODE", "hybrid").strip().lower()`
- `RERANK = _env_bool("RERANK", True)`
- `RERANK_MODEL = os.getenv("RERANK_MODEL", "Xenova/ms-marco-MiniLM-L-6-v2")`
- `RERANK_CANDIDATES = int(os.getenv("RERANK_CANDIDATES", "25"))`

## 6. Acceptance Criteria
- [ ] Importing `app.retriever.book_retriever` succeeds without `QDRANT_URL` set and without `torch` installed.
- [ ] `TextCrossEncoder` works purely via `fastembed` + ONNX Runtime.
- [ ] Default config runs `hybrid` (BM25 + dense via RRF) followed by cross-encoder reranking.
- [ ] All existing tests + new `backend/tests/test_retriever.py` pass.

## 7. Verification Steps
```bash
cd backend
python -m pytest
python -c "from app.retriever.book_retriever import get_reranker; r = get_reranker(); print(list(r.rerank('duty without attachment', ['You have a right to perform your duty.', 'In the beginning God created the heaven.'])))"
```
(The first score should be significantly higher than the second!)
