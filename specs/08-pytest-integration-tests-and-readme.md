# Spec 08: Pytest Integration Test Suite & Portfolio README Polish

## 1. Objective
Build a comprehensive **FastAPI integration test suite** (`pytest` + `TestClient`) verifying every HTTP endpoint, SSE stream, Redis cache HIT/MISS cycle, citation verification guardrail, and metadata filter — and update `README.md` into a crisp, recruiter-ready portfolio document with the new architecture diagram, Docker Compose quickstart, and real measured benchmark numbers.

## 2. Why This Matters
- Currently, `backend/tests/` only has 26 pure unit tests (no FastAPI routes, no streaming, no caching, no citation verification, no health checks are tested via HTTP).
- Strong integration tests prove the entire backend contract works end-to-end without needing live cloud credentials in CI.
- Your `README.md` is the first thing recruiters and interviewers read when they click the GitHub link on your resume — it must match your resume 1-for-1!

## 3. Concepts to Learn First
- **Testing FastAPI with `TestClient`:** [FastAPI — Testing Tutorial](https://fastapi.tiangolo.com/tutorial/testing/)
- **Overriding Dependencies in Tests:** [FastAPI — Testing Dependencies with Overrides](https://fastapi.tiangolo.com/advanced/testing-dependencies/)

## 4. Files to Create / Modify
- **Create:** `backend/tests/conftest.py` — Shared pytest fixtures:
  - Isolated in-memory SQLite DB (`sqlite:///:memory:`) overriding `get_db` so tests never pollute `mythverse.db`.
  - Fresh `TestClient(app)` fixture with mocked retriever, mocked Groq LLM (supporting both normal and streaming responses), and an in-memory fake Redis cache.
  - Rate limiter reset fixture so tests don't trip each other's rate limits.
- **Create:** `backend/tests/test_api_chat.py` — Integration tests for:
  - `GET /` and `GET /health` (checking `dependencies.qdrant` and `dependencies.redis`).
  - `POST /chat/` single mode & compare mode happy paths.
  - `POST /chat/` validation errors (missing book -> 400, blank message -> 422, rate limit exceeded -> 429, LLM failure -> 503 and nothing saved to DB).
  - `POST /chat/` citation verification end-to-end: when mocked LLM returns `[Bhagavad Gita 2:47]` (retrieved) AND `[Bhagavad Gita 9:99]` (hallucinated), response strips `[Bhagavad Gita 9:99]` and returns `citations.verified == ["Bhagavad Gita 2:47"]`, `citations.unverified == ["Bhagavad Gita 9:99"]`, `citations.has_hallucinations == True`.
  - `POST /chat/` Redis cache flow: 1st request returns `X-Cache: MISS`, 2nd identical request returns `X-Cache: HIT` without invoking retriever or LLM a second time!
- **Create:** `backend/tests/test_api_stream.py` — Integration tests for `POST /chat/stream`:
  - Parses real SSE frames (`event:` and `data:`) from `client.stream("POST", "/chat/stream", ...)`.
  - Verifies exact event ordering: `sources` -> one or more `token` -> `citations` -> `done`.
  - Verifies `<think>...</think>` blocks are never leaked in `token` events.
  - Verifies 2nd identical stream request returns `X-Cache: HIT` and `done` event has `{"cached": true}`.
- **Modify:** `backend/pytest.ini` — Register optional `live` marker (`markers = live: tests requiring running Docker Compose services`) so `pytest` runs fast offline by default and `pytest -m live` can optionally test live Docker containers.
- **Modify:** `README.md` — Update the root README to reflect the completed future state:
  - Crisp overview & feature bullets aligned with your resume.
  - Updated Mermaid architecture diagram (FastAPI SSE + Redis Cache + Qdrant Hybrid BM25/Dense RRF + ONNX Cross-Encoder Reranker + Citation Verifier + Docker Compose).
  - 3-command Docker Compose Quickstart (`cp .env.example .env`, `docker compose up --build -d`, `docker compose --profile ingest run --rm ingest`).
  - API Usage examples for both `POST /chat/` and `POST /chat/stream` (SSE `curl -N` example).
  - Updated Evaluation section with real measured `Recall@5`, `MRR`, and `Citation Accuracy` tables from Spec 07.
  - Updated Tests section showing unit + FastAPI integration test counts.

## 5. Acceptance Criteria
- [ ] `cd backend && python -m pytest -v` runs completely offline (zero real Groq/Qdrant/Redis calls) and passes 100% of unit and integration tests.
- [ ] Running `pytest` never modifies or creates `mythverse.db` on disk.
- [ ] `test_api_chat.py` proves citation hallucination blocking AND Redis `MISS -> HIT` caching over real FastAPI HTTP requests.
- [ ] `test_api_stream.py` proves full SSE streaming event sequence and cached stream replay.
- [ ] `README.md` has accurate architecture diagram, Docker instructions, API docs, and real benchmark metrics from Spec 07.

## 6. Verification Steps
```bash
cd backend
python -m pytest -v
```
Review `README.md` and check off every item in `specs/00-master-plan.md` Section 5 (Project Definition of Done)!
