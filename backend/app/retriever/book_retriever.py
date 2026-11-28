import logging

from qdrant_client import QdrantClient, models

from app.config import (
    DENSE_MODEL,
    HYDE_MODEL,
    QDRANT_API_KEY,
    QDRANT_COLLECTION,
    QDRANT_URL,
    RERANK,
    RERANK_CANDIDATES,
    RERANK_MODEL,
    RETRIEVAL_MODE,
    USE_HYDE,
)
from app.services.formatting import (
    clean_llm_response,
    format_reference,
    passage_for_display,
    rerank_by_scores,
)
from app.services.groq_client import client as llm_client

logger = logging.getLogger(__name__)

COLLECTION_NAME = QDRANT_COLLECTION

# How many candidates each retriever (dense / sparse) hands to the fusion step.
PREFETCH_LIMIT = 50

# -----------------------------------
# Lazy-Load Model Initialization
# (keeps start-up memory low on small Render instances)
# -----------------------------------
_dense_model = None
_sparse_model = None
_reranker = None


def get_dense_model():
    global _dense_model
    if _dense_model is None:
        # fastembed runs the embedding model (DENSE_MODEL) through ONNX Runtime.
        # It needs no PyTorch, which keeps memory low enough for Render's free 512 MB tier.
        from fastembed import TextEmbedding

        logger.info("Loading dense embedding model %s into memory...", DENSE_MODEL)
        _dense_model = TextEmbedding(model_name=DENSE_MODEL)
    return _dense_model


def embed_dense(text: str) -> list[float]:
    """Normalized embedding of one text (same model as the vectors stored in Qdrant)."""
    return next(iter(get_dense_model().embed([text]))).tolist()


def get_sparse_model():
    """BM25 model used for the keyword half of hybrid search (loaded only if needed)."""
    global _sparse_model
    if _sparse_model is None:
        from fastembed import SparseTextEmbedding

        logger.info("Loading BM25 sparse model...")
        _sparse_model = SparseTextEmbedding(model_name="Qdrant/bm25")
    return _sparse_model


def get_reranker():
    """Cross-encoder that scores (question, passage) pairs together; loaded only if needed."""
    global _reranker
    if _reranker is None:
        from sentence_transformers import CrossEncoder

        logger.info("Loading reranker model %s...", RERANK_MODEL)
        _reranker = CrossEncoder(RERANK_MODEL)
    return _reranker


def _rerank(query: str, results: list[dict]) -> list[dict]:
    """Re-order the first RERANK_CANDIDATES results; anything after them keeps its order."""

    head, tail = results[:RERANK_CANDIDATES], results[RERANK_CANDIDATES:]

    if len(head) < 2:
        return results

    try:
        scores = get_reranker().predict(
            [(query, result["text"]) for result in head],
            show_progress_bar=False,
        )
    except Exception:
        logger.exception("Reranking failed; keeping the original order")
        return results

    return rerank_by_scores(head, scores) + tail


# -----------------------------------
# Qdrant Client
# -----------------------------------
client = QdrantClient(
    url=QDRANT_URL,
    api_key=QDRANT_API_KEY,
    timeout=60,
)


# -----------------------------------
# HyDE Generator
# -----------------------------------
def generate_hypothetical_document_strict(query: str, religion: str, book: str) -> str:
    """Ask an LLM for a hypothetical passage in the style of the target book.

    Raises an exception if the LLM call fails or returns nothing, so the caller
    (e.g. the evaluation script) can retry instead of silently using the raw query.
    """

    system_prompt = (
        f"You are an expert theologian. The user will ask a question about the {religion} {book}. "
        f"Write a single, highly realistic hypothetical passage in the exact archaic, poetic style "
        f"of the {book} that perfectly answers the underlying intent of the question. "
        f"Do NOT answer the question directly. Do NOT include commentary. "
        f"Example: If the query is 'What does it say about hard work?', output 'And he that laboreth with his hands shall eat of the fruit thereof.'\n"
        f"Output ONLY the passage."
    )

    response = llm_client.chat.completions.create(
        model=HYDE_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": query},
        ],
        temperature=0.5,
        max_tokens=600,
    )

    cleaned = clean_llm_response(response.choices[0].message.content)

    if not cleaned:
        # Reasoning models can spend all max_tokens "thinking" and return nothing.
        raise ValueError("HyDE returned empty text")

    return cleaned


def generate_hypothetical_document(query: str, religion: str, book: str) -> str:
    """Same as the strict version, but falls back to the raw query on any failure.

    Used by the live app, where a failed HyDE call must not break the answer.
    """

    try:
        return generate_hypothetical_document_strict(query, religion, book)

    except Exception as error:
        logger.warning("HyDE generation failed (%s); falling back to the raw query", error)
        return query


# -----------------------------------
# Qdrant queries
# -----------------------------------
def _build_filter(religion: str, book: str) -> models.Filter:
    return models.Filter(
        must=[
            models.FieldCondition(
                key="religion",
                match=models.MatchValue(value=religion),
            ),
            models.FieldCondition(
                key="book",
                match=models.MatchValue(value=book),
            ),
        ]
    )


def _dense_search(dense_query: list[float], query_filter: models.Filter, top_k: int):
    response = client.query_points(
        collection_name=COLLECTION_NAME,
        query=dense_query,
        using="dense",
        query_filter=query_filter,
        limit=top_k,
        with_payload=True,
    )
    return response.points


def _sparse_query(text: str) -> models.SparseVector:
    embedding = next(iter(get_sparse_model().query_embed(text)))

    return models.SparseVector(
        indices=embedding.indices.tolist(),
        values=embedding.values.tolist(),
    )


def _hybrid_search(
    query: str,
    dense_query: list[float],
    query_filter: models.Filter,
    top_k: int,
):
    """Dense + BM25 candidates merged with Reciprocal Rank Fusion, done inside Qdrant."""

    limit = max(PREFETCH_LIMIT, top_k)

    response = client.query_points(
        collection_name=COLLECTION_NAME,
        prefetch=[
            models.Prefetch(
                query=dense_query,
                using="dense",
                filter=query_filter,
                limit=limit,
            ),
            models.Prefetch(
                # BM25 works on the user's own words, so use the original question here.
                query=_sparse_query(query),
                using="sparse",
                filter=query_filter,
                limit=limit,
            ),
        ],
        query=models.FusionQuery(fusion=models.Fusion.RRF),
        limit=top_k,
        with_payload=True,
    )
    return response.points


def _to_result(point) -> dict:
    payload = point.payload or {}

    metadata = {
        "religion": payload.get("religion"),
        "book": payload.get("book"),
        "chapter": payload.get("chapter"),
        "verse": payload.get("verse"),
        "reference": payload.get("reference"),
    }
    metadata["reference"] = format_reference(metadata)

    return {
        "text": passage_for_display(payload.get("text", "")),
        "metadata": metadata,
        "score": point.score,
    }


# -----------------------------------
# Search Function
# -----------------------------------
def search_book(
    query: str,
    religion: str,
    book: str,
    top_k: int = 10,
    *,
    use_hyde: bool | None = None,
    mode: str | None = None,
    hyde_text: str | None = None,
    rerank: bool | None = None,
):
    """Find the most relevant passages of one book.

    use_hyde / mode default to the USE_HYDE / RETRIEVAL_MODE settings; the
    evaluation script overrides them to compare configurations.
    hyde_text lets the evaluation script reuse a cached HyDE passage.
    """

    use_hyde = USE_HYDE if use_hyde is None else use_hyde
    mode = (mode or RETRIEVAL_MODE).lower()
    rerank = RERANK if rerank is None else rerank

    # When reranking we need a wider candidate list than the caller asked for.
    fetch_k = max(top_k, RERANK_CANDIDATES) if rerank else top_k

    if hyde_text is None:
        hyde_text = (
            generate_hypothetical_document(query, religion, book)
            if use_hyde
            else query
        )

    dense_query = embed_dense(hyde_text)

    query_filter = _build_filter(religion, book)

    if mode == "hybrid":
        try:
            points = _hybrid_search(query, dense_query, query_filter, fetch_k)
        except Exception:
            # e.g. fastembed missing or the sparse vector is not set up: keep the app working.
            logger.exception("Hybrid search failed; falling back to dense search")
            points = _dense_search(dense_query, query_filter, fetch_k)
    else:
        points = _dense_search(dense_query, query_filter, fetch_k)

    results = [_to_result(point) for point in points]

    if rerank:
        results = _rerank(query, results)

    return results[:top_k]
