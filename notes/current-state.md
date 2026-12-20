# MythVerse — Current State of the Project

> **Who this document is for:** A developer/learner who wants a crystal-clear map of what already exists in this repository today, how every file fits together, and exactly what is missing compared to the target resume blueprint.

---

## 1. High-Level Summary

Good news first: **MythVerse is already a working RAG application**, not an empty repo!
Today, it is a deployed full-stack app (Next.js frontend on Vercel + FastAPI backend on Render + Qdrant Cloud + Groq LLM) that answers questions from **31,803 verses** (701 Bhagavad Gita verses + 31,102 Bible verses) in **Single** or **Compare** mode.

However, several key engineering features described in your resume are either **not built yet**, **turned off by default**, or **only implemented for local dev**:

- **Already working:** FastAPI backend, Pydantic validation, verse-level ingestion (Gita + Bible), Qdrant dense + BM25 hybrid code, 100-question retrieval evaluation script (`Recall@K`, `MRR`), 26 unit tests.
- **Built partially / needs upgrading:** Hybrid search & cross-encoder reranking are coded in `book_retriever.py` but **disabled in production defaults** (`RETRIEVAL_MODE=dense`, `RERANK=false`), and the reranker requires heavy `torch`/`sentence-transformers` (dev-only). Metadata filtering only filters by `religion` and `book`, not by Bible sub-book (e.g. `Matthew`), `chapter`, or `theme`.
- **Missing completely:** SSE token streaming, programmatic verse-level citation verification, Redis query caching, Docker & Docker Compose, FastAPI integration tests, and automated citation-accuracy evaluation.

---

## 2. How a Request Flows Today

```mermaid
flowchart TD
    U["User in Browser"] --> F["Next.js Frontend (frontend/src/app)"]
    F -->|"POST /chat/ (JSON, non-streaming)"| R["FastAPI Route (app/routes/chat.py)"]
    R -->|"Check in-memory IP limit"| RL["RateLimiter (rate_limiter.py)"]
    R --> LLM["Orchestrator (services/llm.py)"]
    LLM --> RET["Retriever (retriever/book_retriever.py)"]
    RET -->|"1. Embed query with MiniLM (384-d)"| Q[("Qdrant Cloud (31,803 verses)")]
    Q -->|"2. Top 5 dense-search verses"| LLM
    LLM -->|"3. Prompt + verses (no streaming or verifier)"| G["Groq API (LLM)"]
    G -->|"4. Full text answer"| LLM
    LLM -->|"5. Save chat history"| DB[("SQLite (mythverse.db)")]
    R -->|"JSON reply and sources"| F
```

### Step-by-step walkthrough (beginner-friendly)
1. **Frontend (`frontend/src/app/hooks/useChat.ts` & `services/api.ts`)**: When you send a message, the browser makes a normal `fetch("POST /chat/")` call and waits until the **entire** answer is finished (no word-by-word streaming yet).
2. **Validation (`backend/app/models/chat_models.py`)**: FastAPI automatically checks the JSON body using Pydantic (`ChatRequest`). It rejects blank messages, messages over 1,000 characters, or fake `system` roles in chat history.
3. **Rate Limiting (`backend/app/services/rate_limiter.py`)**: Checks an **in-memory Python dictionary** to ensure an IP hasn't sent more than 20 requests in the last 60 seconds. *(Limitation: resets on restart and doesn't work across multiple servers.)*
4. **Retrieval (`backend/app/retriever/book_retriever.py`)**:
   - Turns your question into a 384-number vector using `fastembed` (`all-MiniLM-L6-v2`).
   - Queries **Qdrant Cloud** filtering by `religion` and `book`.
   - Even though `_hybrid_search()` (dense + BM25 via RRF) and `_rerank()` (cross-encoder) exist in this file, `app/config.py` defaults to `RETRIEVAL_MODE="dense"` and `RERANK=False`.
5. **Generation (`backend/app/services/llm.py`)**:
   - Formats the top 5 verses with `build_context()` (putting `[Bhagavad Gita 2:47]` or `[Genesis 1:1]` headers above each verse).
   - Sends a system prompt telling the Groq LLM to answer *only* from those verses and cite them in brackets.
   - Cleans `<think>...</think>` tags with `clean_llm_response()`.
   - **Important gap:** The code never checks if the LLM actually cited real verses from the retrieved list! It blindly trusts the LLM.
6. **Persistence (`backend/app/database/`)**: Saves the user message and assistant reply to a local SQLite file (`mythverse.db`), then returns `{"reply": "...", "sources": [...]}`.

---

## 3. Repository Map (What Every Folder Does Today)

```text
Mythverse/
├── README.md                          # Current project docs + retrieval experiment results
├── backend/
│   ├── requirements.txt               # Production Python deps (FastAPI, Qdrant, fastembed, Groq, SQLAlchemy)
│   ├── requirements-dev.txt           # Dev-only deps (torch, sentence-transformers, pytest, httpx)
│   ├── .env.example                   # Template of required env vars (Groq, Qdrant, feature flags)
│   ├── pytest.ini                     # Pytest configuration
│   ├── app/
│   │   ├── main.py                    # FastAPI app entrypoint, CORS middleware, / and /health routes
│   │   ├── config.py                  # Reads .env variables (models, RETRIEVAL_MODE, RERANK, etc.)
│   │   ├── models/
│   │   │   └── chat_models.py         # Pydantic schemas: ChatRequest, ChatResponse, Source, HistoryItem
│   │   ├── routes/
│   │   │   └── chat.py                # POST /chat/ endpoint + rate limit dependency + SQLite save
│   │   ├── retriever/
│   │   │   └── book_retriever.py      # Dense, Hybrid (RRF), HyDE, and Cross-Encoder rerank logic
│   │   ├── services/
│   │   │   ├── llm.py                 # Prompt construction, single/compare orchestration, Groq call
│   │   │   ├── groq_client.py         # Initializes Groq API client
│   │   │   ├── formatting.py          # Pure text helpers (clean_llm_response, build_context, format_reference)
│   │   │   └── rate_limiter.py        # In-memory sliding-window IP rate limiter
│   │   ├── embeddings/
│   │   │   └── create_embeddings.py   # CLI script: embeds 31,803 verses (dense + BM25) & uploads to Qdrant
│   │   ├── database/
│   │   │   ├── database.py            # SQLAlchemy SQLite engine & session setup
│   │   │   └── models.py              # ChatHistory table definition
│   │   └── vectorstore/
│   │       └── qdrant_setup.py        # Legacy local Qdrant collection setup script
│   ├── data/
│   │   ├── hinduism/processed/bhagavad_gita.json   # 701 structured Gita verses
│   │   └── christianity/processed/bible.json       # 31,102 structured Bible verses
│   ├── scripts/                       # Scripts to download/convert raw Hugging Face datasets
│   ├── evaluation/
│   │   ├── rag_dataset.json           # 100 hand-labeled retrieval benchmark questions
│   │   ├── rag_dataset_pooled.json    # Widened labels approved by LLM judge
│   │   ├── rag_evaluation.py          # Measures Recall@1/3/5/10/100 and MRR across 6 configs
│   │   └── results/                   # Saved Markdown & JSON benchmark reports
│   └── tests/                         # 26 pure unit tests (chat_models, formatting, rate_limiter)
└── frontend/                          # Next.js 16 + React 19 + TypeScript + Tailwind + NextAuth UI
```

---

## 4. Resume vs. Reality — Exact Gap Analysis

This table compares every claim in your resume against the exact code in the repo right now:

| Resume / Blueprint Claim | Current Status | What Exists Today | What Needs to Change |
| --- | --- | --- | --- |
| **Structure-aware verse chunking & metadata schema (`text_source`, `chapter`, `verse`, `theme`)** | Partial | Parses Gita & Bible verse-by-verse with `religion`, `book`, `chapter`, `verse`, `reference`. | Add normalized `text_source` (`bhagavad_gita` / `bible`), Bible `sub_book` (e.g. `Genesis`, `Matthew`), `theme` tags, and payload indexes so users/API can filter by book, chapter, or theme deterministically. |
| **Hybrid search (BM25 + dense via RRF)** | Partial (Disabled) | `_hybrid_search()` using Qdrant `Prefetch` + `Fusion.RRF` + `Qdrant/bm25` is already written! | Default `RETRIEVAL_MODE` is `"dense"`. Make `hybrid` the default production pipeline, refactor Qdrant client initialization for clean DI/testing, and keep fallback safety. |
| **Cross-encoder reranking** | Partial (Dev-only) | `_rerank()` exists using `sentence-transformers` + `torch`, disabled by default (`RERANK=false`). | Swap `sentence-transformers` (`torch` ~2GB+) for `fastembed`'s ONNX `TextCrossEncoder` so reranking works in production and Docker with tiny memory footprint, and enable by default. |
| **FastAPI service with SSE token streaming** | Missing | Only synchronous `POST /chat/` returning full JSON exists. | Add `POST /chat/stream` using FastAPI `StreamingResponse` (`text/event-stream`) + Groq `stream=True`, emitting `sources`, `token`, `citations`, and `done` events (+ wire frontend). |
| **Redis query caching** | Missing | No Redis anywhere in the repo. | Add Redis client + Cache-Aside layer (`services/cache.py`) with deterministic cache keys, TTL, `X-Cache: HIT\|MISS` headers, streaming cache replay, and graceful degradation when Redis is down. |
| **Strict verse-level citation verification** | Missing | Only a prompt instruction asking the LLM to cite `[Book Ch:V]`. No code verifies output. | Build `services/citation_verifier.py` to extract all inline citations, normalize & verify against retrieved chunk references, flag/strip hallucinated verses, and return a `CitationReport`. |
| **Automated evaluation harness (Recall@5, MRR, Citation Accuracy)** | Partial | `rag_evaluation.py` measures Recall@K & MRR over 100 questions. No citation accuracy eval exists. | Add `citation_evaluation.py` (30–50 curated questions) measuring citation verification rate & hallucinated citation rate, plus a unified benchmark runner. |
| **Containerized full stack with Docker Compose** | Missing | Zero `Dockerfile`s or `docker-compose.yml`. | Create `backend/Dockerfile` + root `docker-compose.yml` running **FastAPI + Qdrant + Redis** together with a one-command ingestion profile. |
| **pytest integration tests** | Partial | 26 pure unit tests exist; zero API/endpoint integration tests. | Add FastAPI `TestClient` integration tests covering `/health`, `/chat/`, `/chat/stream` (SSE), citation verification, Redis cache hit/miss, and metadata filtering. |
| **Clean Architecture Diagram & README** | Needs Update | README documents the old Render + Qdrant Cloud + non-streaming dense setup. | Update `README.md` with the new architecture diagram, Docker Compose quickstart, SSE docs, and verified benchmark numbers. |

---

## 5. Concepts Already Used in This Repo (Quick Learning Pointers)

If any part of the *current* repo feels unfamiliar, start with these short resources:

- **FastAPI & Pydantic** (used in `main.py`, `routes/chat.py`, `models/chat_models.py`):
  - [FastAPI Official Tutorial — First Steps & Request Body](https://fastapi.tiangolo.com/tutorial/body/)
  - [Pydantic V2 Models & Validators](https://docs.pydantic.dev/latest/concepts/models/)
- **Embeddings & Vector Databases** (used in `create_embeddings.py`, `book_retriever.py`):
  - [3Blue1Brown — But what is a GPT? (Word Embeddings Intuition)](https://www.youtube.com/watch?v=wjZofJX0v4M)
  - [Qdrant Quickstart & Concepts (Collections, Points, Payloads)](https://qdrant.tech/documentation/concepts/)
- **Basic RAG Architecture** (used in `services/llm.py`):
  - [Pinecone — What is Retrieval-Augmented Generation (RAG)?](https://www.pinecone.io/learn/retrieval-augmented-generation/)
- **Pytest Basics** (used in `backend/tests/`):
  - [Pytest Official Get Started Guide](https://docs.pytest.org/en/stable/getting-started.html)

---

*Next step: Read [future-state.md](file:///K:/projects/Mythverse/notes/future-state.md) to see the target architecture and learn every new concept we are about to add.*
