# MythVerse — Future State & Learning Guide

> **Who this document is for:** A developer/learner who wants to understand **what** we are building, **why** each piece exists (especially for SDE / Applied AI interviews), and **where to learn** every new concept before or while implementing the specs.

---

## 1. Target Architecture Overview

When all 8 specs in `specs/` are complete, MythVerse will be a production-grade, containerized, locally reproducible **Multi-Text Scripture RAG Engine** running with a single `docker compose up` command.

```mermaid
flowchart TD
    Client["Client / Next.js UI / curl"]

    subgraph Docker["Docker Compose Stack"]
        API["FastAPI Backend (/chat and /chat/stream SSE)"]
        Cache[("Redis (Query Cache + Rate Limiter)")]
        Qdrant[("Qdrant (Dense + BM25 Sparse + Payload Indexes)")]
        Rerank["ONNX Cross-Encoder Reranker (fastembed)"]
        Verifier["Strict Citation Verifier"]
        SQLite[("SQLite (Chat History)")]
    end

    Groq["Groq LLM API (Token Streaming)"]

    Client -->|"1. Question + Filters"| API
    API -->|"2. Check cache key"| Cache
    API -->|"3. On MISS: Hybrid Search (Dense + BM25 RRF)"| Qdrant
    Qdrant -->|"Top 25 fused candidates"| Rerank
    Rerank -->|"4. Top 5 reranked verses"| API
    API -->|"5. Stream prompt + Top 5 verses"| Groq
    Groq -->|"6. Token stream"| API
    API -->|"7. Stream SSE tokens"| Client
    API -->|"8. Verify citations vs Top 5"| Verifier
    Verifier -->|"9. Emit citations and done events"| Client
    API -->|"10. Store result with TTL"| Cache
    API -->|"11. Save history"| SQLite
```

---

## 2. The 4 Engineering Pillars Explained Simply

### Pillar 1: Structure-Aware Ingestion & Metadata Schema
**The beginner mistake:** Taking a huge PDF/text of the Bible or Gita and chopping it blindly every 500 characters. That splits verses in half, loses chapter/verse numbers, and mixes different books together.

**What MythVerse will do:**
- Every single verse is its own atomic unit ("chunk") with rich structured metadata:
  ```json
  {
    "text_source": "bible",
    "religion": "Christianity",
    "book": "Bible",
    "sub_book": "Matthew",
    "chapter": 5,
    "verse": 9,
    "reference": "Matthew 5:9",
    "themes": ["peace", "compassion"]
  }
  ```
- Qdrant builds **payload indexes** on `text_source`, `religion`, `book`, `sub_book`, `chapter`, and `themes`.
- **Why this matters in interviews:** Before vector search even runs, Qdrant filters out non-matching verses deterministically. Asking *"Only Gita, Chapter 2"* or *"Compare duty in Gita vs. Matthew"* can **never** leak verses from the wrong scripture.

---

### Pillar 2: Hybrid Search (Dense + BM25 via RRF) + Cross-Encoder Reranking
**Why plain vector search ("dense search") isn't enough:**
- **Dense embeddings** (e.g., `all-MiniLM-L6-v2`) understand *meaning/synonyms* (e.g., "inner peace" matches "tranquility of mind"), **but** they often struggle with exact proper nouns, rare terms, or specific terminology (e.g., `Arjuna`, `Dharma`, `Beatitudes`, `Kurukshetra`).
- **BM25 (Sparse / Lexical search)** is classic keyword search (like search engines have used for decades). It nails exact word matches and rare terms, **but** misses synonyms ("anxiety" won't match "be careful for nothing").

**How Hybrid Search + Reranking combines the best of both worlds (2-stage retrieval):**
1. **Stage 1 — Parallel Recall + Reciprocal Rank Fusion (RRF):**
   - Run Dense search (top 50) AND BM25 search (top 50) inside Qdrant at the same time.
   - Merge the two ranked lists using **RRF**:
     $$\text{RRF}(d) = \frac{1}{k + \text{rank}_{\text{dense}}(d)} + \frac{1}{k + \text{rank}_{\text{bm25}}(d)} \quad (k = 60)$$
   - A verse that ranks high in *both* dense and keyword search rockets to the top.
2. **Stage 2 — Cross-Encoder Reranking:**
   - Embedding models (bi-encoders) encode the question and each verse *separately* — fast, so you can search 31,803 verses in milliseconds, but less accurate.
   - A **Cross-Encoder** reads `(question, verse)` *together* in one neural network pass, letting every word of the question attend to every word of the verse. It is too slow for 31,803 verses, **but fast enough for the top 30 candidates**!
   - By using `fastembed`'s **ONNX** `TextCrossEncoder` (`Xenova/ms-marco-MiniLM-L-6-v2`), we get cross-encoder reranking with **no PyTorch** (~100 MB instead of ~2.5 GB), so it runs smoothly inside Docker.

---

### Pillar 3: Grounded Streaming API, Citation Verification & Redis Caching

#### A. Server-Sent Events (SSE) Token Streaming
- Without streaming, the user stares at a loading spinner for 3–6 seconds until the LLM finishes the entire paragraph.
- With **SSE** (`Content-Type: text/event-stream`), FastAPI sends small chunks over a single HTTP connection as soon as each token arrives from Groq:
  ```text
  event: sources
  data: [{"reference": "Bhagavad Gita 2:47", "text": "..."}]

  event: token
  data: {"text": "According "}

  event: token
  data: {"text": "to [Bhagavad Gita 2:47]..."}

  event: citations
  data: {"verified": ["Bhagavad Gita 2:47"], "unverified": [], "citation_accuracy": 1.0}

  event: done
  data: {"cached": false}
  ```
- **Why SSE instead of WebSockets?** WebSockets are two-way (needed for chatrooms/games). LLM streaming is one-way (server -> client) over standard HTTP, so SSE is simpler, works cleanly with proxies/load balancers, and is the industry standard (OpenAI, Anthropic, Groq all use SSE).

#### B. Strict Verse-Level Citation Verification
- Asking an LLM *"Please only cite provided verses"* in the prompt is **not a guarantee**. LLMs can still hallucinate famous verses from pretraining memory (like citing `[John 3:16]` or `[Bhagavad Gita 2:47]` even when that verse wasn't retrieved).
- **Programmatic verification (`citation_verifier.py`)**:
  1. Regex extracts every inline bracketed citation from the LLM response (e.g., `[Bhagavad Gita 2:47]`, `[Gita 2.47]`, `[Matthew 5:9]`).
  2. Normalizes each citation into a canonical form (`bhagavad gita 2:47`, `matthew 5:9`).
  3. Checks each citation against the set of references in the retrieved `sources`.
  4. Any citation **not** in the retrieved sources is flagged as `unverified` (hallucinated) and optionally stripped or marked `[citation unverified]`, and a `citation_accuracy` score (`verified / total_cited`) is returned.

#### C. Redis Query Caching (Cache-Aside Pattern)
- Embedding + Qdrant + Rerank + LLM call costs latency (seconds) and API quota.
- With **Redis** (an ultra-fast in-memory key-value store):
  1. Hash the normalized request `(mode, question, filters, retrieval_mode, rerank)` into a deterministic cache key like `mythverse:chat:v1:<sha256>`.
  2. **Cache HIT:** Return the saved answer + sources + citation report in **<10 ms** (zero LLM cost, zero vector search!) and set HTTP header `X-Cache: HIT`. For SSE, replay the cached events immediately.
  3. **Cache MISS:** Run the full RAG pipeline, store the result in Redis with a TTL (e.g., 1 hour), and return with `X-Cache: MISS`.
  4. **Fail-open design:** If Redis is down, log a warning and run the RAG pipeline normally so the app never crashes.

---

### Pillar 4: Evaluation Harness, Containerization & Testing

#### A. Automated Evaluation Harness
- You can't improve what you don't measure. Our evaluation harness measures **both** halves of RAG:
  1. **Retrieval Quality** (`rag_evaluation.py` over 100 questions):
     - **Recall@5:** In what % of questions did the correct verse appear in the top 5 results?
     - **MRR (Mean Reciprocal Rank):** On average, how close to #1 was the first correct verse? (Rank 1 = `1.0`, Rank 2 = `0.5`, Rank 5 = `0.2`, missed = `0.0`).
  2. **Generation Grounding** (`citation_evaluation.py` over 30–50 questions):
     - **Citation Verification Rate:** % of all inline citations that genuinely exist in the retrieved chunks.
     - **Hallucinated Citation Rate:** % of answers containing at least one fabricated/unretrieved citation (target: `0%` after verifier enforcement).

#### B. Docker & Docker Compose
- **Dockerfile:** A recipe that packages Python 3.12 + dependencies + your FastAPI app into a portable container image so it runs identically on your laptop, a teammate's Mac, or a cloud server.
- **Docker Compose (`docker-compose.yml`):** Starts **3 services** together with one command (`docker compose up`):
  1. `qdrant` (local vector DB with persistent volume — no more expired free cloud clusters!)
  2. `redis` (local in-memory cache)
  3. `backend` (FastAPI app connected to `qdrant` and `redis` over Docker's internal network)

#### C. Pytest Integration Tests
- Unit tests verify one function in isolation (e.g., `clean_llm_response()`).
- **Integration tests** spin up the real FastAPI app via `TestClient` / `httpx` and test the full HTTP contract: status codes, Pydantic errors, `POST /chat/`, `POST /chat/stream` SSE event parsing, `X-Cache: MISS -> HIT` behavior, and citation verifier blocking hallucinated verses.

---

## 3. Curated Learning Roadmap (External Resources)

Since you are learning these concepts fresh, here is a focused, beginner-friendly list of external resources mapped to each spec. You don't need to watch/read everything upfront — **study each topic right before running its spec!**

| Spec | New Concepts | Recommended Free Learning Resources |
| --- | --- | --- |
| **Spec 01** | Chunking Strategies & Metadata Filtering | • [Qdrant — Filtering & Payload Indexes](https://qdrant.tech/documentation/concepts/filtering/)<br>• [Pinecone — Chunking Strategies for LLM Applications](https://www.pinecone.io/learn/chunking-strategies/) |
| **Spec 02** | BM25, Hybrid Search, RRF, Cross-Encoders, ONNX | • [Qdrant — Hybrid Queries & RRF](https://qdrant.tech/documentation/concepts/hybrid-queries/)<br>• [SBERT — Retrieve & Re-Rank (Bi-Encoder vs Cross-Encoder)](https://www.sbert.net/examples/applications/retrieve_rerank/README.html)<br>• [FastEmbed — Reranking with ONNX](https://qdrant.github.io/fastembed/examples/Reranking_with_FastEmbed/) |
| **Spec 03** | RAG Grounding, Citation Verification, Regex in Python | • [Python `re` (Regular Expressions) HOWTO](https://docs.python.org/3/howto/regex.html)<br>• [Anthropic — Reducing Hallucinations & Citations](https://docs.anthropic.com/en/docs/test-and-evaluate/strengthen-guardrails/reduce-hallucinations) |
| **Spec 04** | Server-Sent Events (SSE) & FastAPI Streaming | • [MDN Web Docs — Using Server-Sent Events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events)<br>• [FastAPI — StreamingResponse](https://fastapi.tiangolo.com/advanced/custom-response/#streamingresponse)<br>• [Groq Docs — Streaming Chat Completions](https://console.groq.com/docs/text-chat#streaming) |
| **Spec 05** | Redis, Cache-Aside Pattern, TTL, `redis-py` | • [Redis — Caching Patterns (Cache-Aside)](https://redis.io/glossary/cache-aside/)<br>• [redis-py Official Quickstart](https://redis.io/docs/latest/develop/clients/redis-py/) |
| **Spec 06** | Docker, Dockerfiles, Docker Compose, Healthchecks | • [Docker Official — Get Started / Containerize Python](https://docs.docker.com/guides/python/)<br>• [Docker Compose Overview](https://docs.docker.com/compose/) |
| **Spec 07** | IR Evaluation Metrics (Recall@K, MRR) & RAG Eval | • [Pinecone — Evaluation Measures in Information Retrieval (Recall@K, MRR)](https://www.pinecone.io/learn/offline-evaluation/) |
| **Spec 08** | FastAPI Testing (`TestClient`, Dependency Overrides, Mocking) | • [FastAPI — Testing Tutorial](https://fastapi.tiangolo.com/tutorial/testing/)<br>• [FastAPI — Dependency Overrides in Tests](https://fastapi.tiangolo.com/advanced/testing-dependencies/) |

---

*Next step: Open [00-master-plan.md](file:///K:/projects/Mythverse/specs/00-master-plan.md) to see the step-by-step build plan and how to implement each spec incrementally.*
