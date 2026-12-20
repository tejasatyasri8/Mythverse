# Spec 05: Redis Query Caching (& Optional Distributed Rate Limiting)

## 1. Objective
Add a **fail-open Redis query caching layer** (`backend/app/services/cache.py`) using the Cache-Aside pattern so repeated questions return instant cached responses (with `X-Cache: HIT` / `X-Cache: MISS` headers) for both `POST /chat/` and `POST /chat/stream`, while gracefully falling back to normal execution if Redis is unavailable.

## 2. Why This Matters
- Every RAG request pays for embedding generation, Qdrant hybrid search, cross-encoder reranking, and an LLM API call (1–4 seconds + API rate limits).
- Common scripture questions (e.g., *"What does the Gita say about karma?"*, *"What does the Bible say about forgiveness?"*) are asked repeatedly.
- Redis serves cached answers in **<10 ms** with zero LLM cost.
- Using a **fail-open** wrapper ensures that even if Redis is not running locally or restarts in production, MythVerse never crashes.

## 3. Concepts to Learn First
- **Cache-Aside Pattern & TTL:** [Redis — Cache-Aside Glossary](https://redis.io/glossary/cache-aside/)
- **Python Redis Client (`redis-py`):** [redis-py Quickstart](https://redis.io/docs/latest/develop/clients/redis-py/)

## 4. Files to Create / Modify
- **Modify:** `backend/requirements.txt` — Add `redis>=5.0.0`.
- **Modify:** `backend/app/config.py` & `backend/.env.example` — Add:
  - `REDIS_URL = os.getenv("REDIS_URL", "")` (e.g. `redis://localhost:6379/0` or `redis://redis:6379/0` in Docker)
  - `CACHE_ENABLED = _env_bool("CACHE_ENABLED", True)`
  - `CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "3600"))`
- **Create:** `backend/app/services/cache.py` — `QueryCache` class with deterministic key builder, `get()`, `set()`, `ping()`, and fail-open error handling.
- **Modify:** `backend/app/routes/chat.py`:
  - Only cache stateless queries (when `request.history` is empty, OR hash the normalized history too — **recommended:** only cache when `len(request.history) == 0` so multi-turn follow-up context never serves stale single-turn answers!).
  - On `POST /chat/`: check cache before `generate_response()`. Set response header `X-Cache: HIT` or `X-Cache: MISS`. Store successful result on MISS.
  - On `POST /chat/stream`: check cache before streaming. On HIT, immediately replay SSE events (`sources` -> `token` -> `citations` -> `done` with `{"cached": true}`) and set `X-Cache: HIT`. On MISS, stream normally and cache the verified result when `done`.
- **Create:** `backend/tests/test_cache.py` — Unit tests verifying deterministic cache key normalization (case/whitespace insensitivity, different filters produce different keys), HIT/MISS behavior with an in-memory fake Redis client, and fail-open behavior when Redis raises `ConnectionError`.

## 5. Detailed Requirements

### 5.1 Deterministic Cache Key (`cache.py`)
```python
def build_cache_key(
    *,
    mode: str,
    message: str,
    religion: str | None = None,
    holy_book: str | None = None,
    first_religion: str | None = None,
    first_book: str | None = None,
    second_religion: str | None = None,
    second_book: str | None = None,
    sub_book: str | None = None,
    chapter: int | None = None,
    theme: str | None = None,
    retrieval_mode: str = "hybrid",
    rerank: bool = True,
) -> str:
```
- Normalize `message` by lowercasing, stripping, and collapsing whitespace (`"  What is  Karma? "` == `"what is karma?"`).
- Serialize a sorted JSON payload and hash with `hashlib.sha256`.
- Prefix key with `mythverse:chat:v1:<digest>`.
- Including `retrieval_mode` and `rerank` in the key prevents serving stale dense-only answers after switching to hybrid+rerank!

### 5.2 Fail-Open `QueryCache` (`cache.py`)
- Accept an optional `redis_client` in `__init__` so tests can inject a fake client without needing a live Redis server.
- If `CACHE_ENABLED` is `False` or `REDIS_URL` is empty (and no client injected), operate as a safe no-op (`get()` returns `None`, `set()` does nothing).
- Wrap all Redis calls (`get`, `setex`, `ping`) in `try ... except Exception:` and log a warning without raising.
- Never cache greetings or error responses (`GenerationError`).

### 5.3 Optional Stretch: Redis Rate Limiter
- Keep the existing `RateLimiter` in `rate_limiter.py` as default fallback; optionally add a `RedisRateLimiter` using a Redis sorted set (`ZREMRANGEBYSCORE` + `ZCARD` + `ZADD` + `EXPIRE`) when Redis is configured.

## 6. Acceptance Criteria
- [ ] Identical first-turn queries with different casing/extra spaces produce the exact same cache key.
- [ ] Changing `holy_book`, `sub_book`, `chapter`, `theme`, `mode`, `retrieval_mode`, or `rerank` produces a different cache key.
- [ ] `POST /chat/` sets `X-Cache: MISS` on first request and `X-Cache: HIT` on second request (without calling the LLM or Qdrant again).
- [ ] `POST /chat/stream` replays cached SSE events cleanly with `{"cached": true}` in `done`.
- [ ] If Redis is down or `REDIS_URL` is unset, the API works normally without errors.
- [ ] All tests (including `test_cache.py`) pass.

## 7. Verification Steps
```bash
cd backend
python -m pytest tests/test_cache.py -v
python -m pytest
```
