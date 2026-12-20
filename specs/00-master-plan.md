# MythVerse — Master Upgrade Plan

This master plan breaks down the full transformation of MythVerse into **8 self-contained, incremental specifications**. Each spec can be handed to an AI coding assistant (or built by hand) one at a time, tested, and committed to Git before moving to the next.

---

## 1. Resume-to-Spec Traceability Matrix

Every single technical claim on your resume is directly backed by real, tested code across these 8 specs:

| Resume Claim | Specs That Deliver It |
| --- | --- |
| *"Structure-aware verse chunking, metadata filtering"* | **Spec 01** (`01-metadata-and-ingestion.md`) |
| *"Hybrid search (BM25 + dense embeddings via Reciprocal Rank Fusion) with cross-encoder reranking"* | **Spec 02** (`02-hybrid-search-and-onnx-reranker.md`) |
| *"Strict verse-level citation verification against retrieved chunks to prevent hallucinated references"* | **Spec 03** (`03-citation-verification.md`) |
| *"FastAPI service with SSE token streaming"* | **Spec 04** (`04-sse-streaming-api.md`) |
| *"Redis query caching"* | **Spec 05** (`05-redis-query-caching.md`) |
| *"Containerized the full stack with Docker Compose"* | **Spec 06** (`06-docker-and-compose.md`) |
| *"Automated retrieval evaluation harness (Recall@5, MRR) [and citation accuracy] over a curated benchmark set"* | **Spec 07** (`07-evaluation-harness.md`) |
| *"pytest integration tests" & clean portfolio README* | **Spec 08** (`08-pytest-integration-tests-and-readme.md`) |

---

## 2. Spec Dependency Graph & Execution Order

Follow the specs in strict numerical order (`01` -> `08`). Each spec builds cleanly on the previous one without breaking existing functionality.

```mermaid
flowchart TD
    S1["01: Metadata and Ingestion Schema"] --> S2["02: Hybrid Search + ONNX Reranker"]
    S2 --> S3["03: Citation Verification"]
    S3 --> S4["04: SSE Token Streaming API"]
    S4 --> S5["05: Redis Query Caching"]
    S5 --> S6["06: Docker and Docker Compose"]
    S6 --> S7["07: Evaluation Harness"]
    S7 --> S8["08: Pytest Integration Tests and README"]
```

---

## 3. Spec Index

| # | File | Goal | Estimated Complexity |
| --- | --- | --- | --- |
| 01 | [01-metadata-and-ingestion.md](file:///K:/projects/Mythverse/specs/01-metadata-and-ingestion.md) | Enrich verse metadata (`text_source`, `sub_book`, `chapter`, `verse`, `themes`) + Qdrant payload indexes + deterministic metadata filters | Small–Medium |
| 02 | [02-hybrid-search-and-onnx-reranker.md](file:///K:/projects/Mythverse/specs/02-hybrid-search-and-onnx-reranker.md) | Switch cross-encoder reranker from PyTorch to ONNX (`fastembed`), enable Hybrid (BM25 + Dense + RRF) + Rerank by default, make Qdrant client injectable | Medium |
| 03 | [03-citation-verification.md](file:///K:/projects/Mythverse/specs/03-citation-verification.md) | Build programmatic verse-level citation extractor & verifier (`citation_verifier.py`) and attach `CitationReport` to responses | Medium |
| 04 | [04-sse-streaming-api.md](file:///K:/projects/Mythverse/specs/04-sse-streaming-api.md) | Add `POST /chat/stream` SSE streaming endpoint with Groq `stream=True`, live `<think>` filtering, post-stream citation verification, and frontend SSE wiring | Medium–Large |
| 05 | [05-redis-query-caching.md](file:///K:/projects/Mythverse/specs/05-redis-query-caching.md) | Add fail-open Redis query caching (`X-Cache: HIT/MISS`, deterministic keys, TTL, SSE cache replay) + optional Redis rate limiter | Medium |
| 06 | [06-docker-and-compose.md](file:///K:/projects/Mythverse/specs/06-docker-and-compose.md) | Create `backend/Dockerfile` and root `docker-compose.yml` (FastAPI + Qdrant + Redis + one-shot `ingest` profile) + dependency-aware `/health` | Medium |
| 07 | [07-evaluation-harness.md](file:///K:/projects/Mythverse/specs/07-evaluation-harness.md) | Add `citation_evaluation.py` (30–50 curated questions) + unified benchmark runner outputting Recall@5, MRR, and Citation Accuracy tables | Medium |
| 08 | [08-pytest-integration-tests-and-readme.md](file:///K:/projects/Mythverse/specs/08-pytest-integration-tests-and-readme.md) | Add FastAPI `TestClient` integration test suite + update `README.md` with new architecture diagram, Docker quickstart, and measured benchmarks | Medium |

---

## 4. How to Use These Specs with AI (Recommended Workflow)

Because you are **both building the project and learning the concepts**, follow this 4-step loop for every spec:

1. **Learn first (10–15 mins):** Check the *"Concepts to Learn"* section in the spec (and [notes/future-state.md](file:///K:/projects/Mythverse/notes/future-state.md)) so you understand *why* the spec is designed that way.
2. **Start a clean Git branch (optional but great habit):**
   ```bash
   git checkout -b feat/spec-01-metadata
   ```
3. **Ask AI to implement the single spec:**
   > *"Please read `specs/01-metadata-and-ingestion.md` carefully and implement all requirements. Run the verification steps and pytest when done, and explain the key changes to me as a learner."*
4. **Verify, review the diff, and commit:**
   - Run `python -m pytest` inside `backend/`.
   - Read through `git diff` and ask the AI to explain any line you don't understand.
   - Commit your working changes (`git commit -m "feat: implement spec 01 metadata and ingestion"`).

---

## 5. Project Definition of Done

The repo is 100% aligned with your resume when all of the following are true:
- [ ] `docker compose up --build` starts FastAPI, Qdrant, and Redis cleanly on a fresh machine.
- [ ] `docker compose --profile ingest run --rm ingest` populates local Qdrant with all 31,803 verses with `text_source`, `sub_book`, `chapter`, `verse`, and `themes` payload indexes.
- [ ] `POST /chat/stream` streams real tokens over SSE (`sources` -> `token` -> `citations` -> `done`) using Hybrid Search (BM25 + Dense + RRF) + ONNX Cross-Encoder Reranking.
- [ ] Repeated identical queries return `X-Cache: HIT` from Redis in <20 ms.
- [ ] Every inline citation in the answer is programmatically verified against retrieved chunks (`verified` / `unverified` / `citation_accuracy`), and hallucinated citations are flagged/stripped.
- [ ] Evaluation scripts produce reproducible Markdown/JSON reports for `Recall@5`, `MRR`, and `Citation Accuracy`.
- [ ] `pytest` passes all unit and FastAPI integration tests with zero failures.
- [ ] `README.md` accurately reflects the architecture, Docker setup, API usage, and real evaluation metrics.
