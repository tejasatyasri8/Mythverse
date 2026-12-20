# Spec 06: Dockerization & Full-Stack Docker Compose

## 1. Objective
Containerize the MythVerse backend and orchestrate the full stack (**FastAPI + Qdrant + Redis**) with `docker-compose.yml` so anyone (including interviewers or yourself on a fresh machine) can boot the entire RAG engine locally with one command — plus a one-shot `ingest` profile to index all 31,803 verses into local Qdrant.

## 2. Why This Matters
- Currently there is no `Dockerfile` and no `docker-compose.yml`, and the app depends on Qdrant Cloud's free tier (which deletes inactive clusters).
- Containerizing FastAPI + Qdrant + Redis proves production infrastructure skills and makes the project 100% reproducible offline/locally (except the Groq LLM API key).

## 3. Concepts to Learn First
- **Containerizing a Python App (Dockerfile):** [Docker Official — Python Guide](https://docs.docker.com/guides/python/)
- **Multi-Container Apps with Docker Compose:** [Docker Compose Overview](https://docs.docker.com/compose/)

## 4. Files to Create / Modify
- **Create:** `backend/Dockerfile` — Clean Python 3.12-slim image installing `requirements.txt`, copying `app/`, `data/`, and `evaluation/`, exposing port `8000`, and running `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
- **Create:** `backend/.dockerignore` — Exclude `venv/`, `__pycache__/`, `.env`, `*.db`, `.pytest_cache/`, `evaluation/results/` bloat.
- **Create:** `docker-compose.yml` (at repository root `Mythverse/docker-compose.yml`) — Orchestrates:
  - `qdrant` (`qdrant/qdrant:v1.13.4` or latest stable v1.x) on ports `6333:6333`, `6334:6334`, with named volume `qdrant_storage:/qdrant/storage` and healthcheck.
  - `redis` (`redis:7-alpine`) on port `6379:6379`, with healthcheck (`redis-cli ping`).
  - `backend` (built from `./backend/Dockerfile`) on port `8000:8000`, `depends_on` healthy `qdrant` and `redis`, passing `QDRANT_URL=http://qdrant:6333`, `REDIS_URL=redis://redis:6379/0`, `GROQ_API_KEY=${GROQ_API_KEY}`, etc., with a persistent volume for SQLite & FastEmbed model cache (`fastembed_cache`) so models aren't re-downloaded on every container restart!
  - `ingest` (same image as `backend`, under `profiles: ["ingest"]`) running `python -m app.embeddings.create_embeddings --collection mythverse --text clean --overwrite-live` against `http://qdrant:6333`.
- **Create:** `.env.example` (at repository root) — Minimal root env template for Docker Compose (`GROQ_API_KEY`, `LLM_MODEL`, `RETRIEVAL_MODE`, `RERANK`).
- **Modify:** `backend/app/main.py` — Upgrade `GET /health` to return dependency health status:
  ```json
  {
    "status": "ok",
    "dependencies": {
      "qdrant": "ok",
      "redis": "ok"
    }
  }
  ```
  (Still returning HTTP 200 with `"status": "degraded"` if Redis is optional/down, or reporting `"unconfigured"` when `REDIS_URL` is unset, so existing health probes never break.)

## 5. Detailed Requirements

### 5.1 `backend/Dockerfile` Best Practices
- Base image: `python:3.12-slim`
- Set `PYTHONDONTWRITEBYTECODE=1` and `PYTHONUNBUFFERED=1`
- Copy `requirements.txt` first and run `pip install --no-cache-dir -r requirements.txt` so Docker layer caching avoids reinstalling dependencies on every code edit!
- Run as a non-root user (good security hygiene) or ensure writable `/app/data` and `/tmp/fastembed_cache` for SQLite & ONNX model downloads.
- Include a `HEALTHCHECK` hitting `http://localhost:8000/health`.

### 5.2 `docker-compose.yml` Service Networking
- Inside Docker Compose, containers talk by service name:
  - `QDRANT_URL=http://qdrant:6333`
  - `QDRANT_API_KEY=` (empty for local Qdrant)
  - `REDIS_URL=redis://redis:6379/0`
- Mount a named volume for FastEmbed cache (e.g., `FASTEMBED_CACHE_PATH=/cache/fastembed` mapped to volume `model_cache:/cache/fastembed`) so the MiniLM + BM25 + Cross-Encoder ONNX models download only once!

### 5.3 Dependency-Aware `/health` Endpoint (`main.py`)
- Check Qdrant connectivity via `get_qdrant_client().get_collections()` (caught in `try/except`, short timeout).
- Check Redis connectivity via `query_cache.ping()` (`"ok"`, `"unavailable"`, or `"disabled"`).
- Keep `/health` fast and safe (never leak secrets or stack traces).

## 6. Acceptance Criteria
- [ ] `docker compose config` validates with zero syntax errors.
- [ ] `docker compose up --build -d` starts `qdrant`, `redis`, and `backend` cleanly.
- [ ] `GET http://localhost:8000/health` returns `{"status": "ok", "dependencies": {"qdrant": "ok", "redis": "ok"}}`.
- [ ] `docker compose --profile ingest run --rm ingest` indexes all 31,803 verses into the local Qdrant container.
- [ ] `POST http://localhost:8000/chat/stream` works end-to-end against the Docker Compose stack and caches repeated queries in Redis.

## 7. Verification Steps
```bash
docker compose config
docker compose up --build -d
curl http://localhost:8000/health
docker compose --profile ingest run --rm ingest
docker compose down
```
