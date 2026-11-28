# MythVerse

An AI scripture assistant that answers questions from the **Bhagavad Gita** and the **Bible** using **Retrieval-Augmented Generation (RAG)**. Every answer is built only from verses retrieved from a vector database, and every verse used is cited and shown to the user.

**Live app:** https://mythverse-seven.vercel.app/
**API docs:** https://mythverse-backend.onrender.com/docs

> The backend runs on a free Render instance. If it has been idle, the first request can take about 50 seconds while it wakes up.

---

## What it does

- Pick a religion and a book, then ask a question in plain language.
- **Single mode:** answers from one book. **Compare mode:** compares teachings across two books.
- The answer cites its verses, for example `[Bhagavad Gita 2:47]`, and a collapsible **Sources** list shows the exact passages so users can verify the answer.
- Google sign-in, chat history in the session, friendly error messages, and a warm-up ping that hides the cold start.

## Why RAG

A plain language model can invent verses that do not exist. MythVerse first searches the real text, then instructs the model to answer **only** from the retrieved verses and to cite them. Retrieval is filtered by religion and book, so a Gita question can never return a Bible verse.

## Architecture

```mermaid
flowchart LR
    U[User] --> F[Next.js frontend<br/>Vercel]
    F -- POST /chat/ --> B[FastAPI backend<br/>Render]
    B -- 1. embed question<br/>fastembed + MiniLM --> B
    B -- 2. filtered vector search --> Q[(Qdrant Cloud)]
    Q -- top 5 verses --> B
    B -- 3. verses + rules --> G[Groq<br/>gpt-oss-120b]
    G -- cited answer --> B
    B -- answer + sources --> F
```

**Request flow**

1. The frontend sends the question, selected book and recent history to `POST /chat/`.
2. The backend validates the request (Pydantic), applies a per-IP rate limit, and answers greetings directly without searching.
3. The question is embedded into a 384-dimension vector with `all-MiniLM-L6-v2`.
4. Qdrant returns the top 5 closest verses, filtered by religion and book.
5. The verses are labelled with their references and sent to the LLM with strict rules: use only these passages and cite them.
6. The backend returns the answer and the sources. Chat history is saved only after a successful answer.

## Tech stack

| Layer | Technology | Why |
| --- | --- | --- |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4 | Standard stack, free hosting on Vercel |
| Auth | NextAuth with Google OAuth | No passwords stored |
| Backend | Python 3.12, FastAPI, Uvicorn, Pydantic | Fast, typed, automatic input validation and `/docs` |
| Embeddings | `all-MiniLM-L6-v2` (384-d) via fastembed and ONNX Runtime | Small, fast on CPU, no PyTorch needed at runtime |
| Vector DB | Qdrant Cloud | Free tier, payload filters, dense and sparse vectors, built-in rank fusion |
| LLM | Groq, `openai/gpt-oss-120b` | Fast inference, free tier, OpenAI-compatible API |
| Storage | SQLAlchemy and SQLite | Zero-setup chat history |
| Tests | pytest | 26 tests |
| Deployment | Render (backend), Vercel (frontend) | Free tiers, deploy on every push to main |

About 31,800 verses are indexed. Each is stored with `religion`, `book`, `chapter` and `verse` metadata, with payload indexes for fast filtering.

## Retrieval evaluation

Search quality is measured, not assumed. A 100-question set (`backend/evaluation/rag_dataset.json`) lists the verse that should be found for each question. The script `backend/evaluation/rag_evaluation.py` compares six retrieval set-ups on the same questions.

| Set-up | Recall@1 | Recall@3 | Recall@5 | Recall@10 | Recall@100 | MRR |
| --- | --- | --- | --- | --- | --- | --- |
| Dense (production) | 21% | 32% | 47% | 56% | 88% | 0.316 |
| HyDE | 29% | 39% | 43% | 56% | 76% | 0.370 |
| Hybrid (dense + BM25, RRF) | 18% | 37% | 42% | 57% | 85% | 0.302 |
| Hybrid + HyDE | 24% | 44% | 49% | 61% | 80% | 0.362 |
| Dense + cross-encoder rerank | 21% | 33% | 40% | 52% | 88% | 0.311 |
| Hybrid + rerank | 19% | 30% | 40% | 58% | 85% | 0.297 |

HyDE rows use `qwen/qwen3.8-27b` to write the hypothetical passages.

**How to read this honestly**

- 100 questions means differences under about 5 points are noise. HyDE output also varies between runs, so its MRR sits in roughly 0.37 to 0.40.
- HyDE puts the correct verse nearer the top more often (Recall@1 21% to 29%) but loses it more often deep in the list (Recall@100 88% to 76%), and it adds an extra LLM call that the free tier rate-limits.
- Hybrid search and reranking did not clearly beat plain dense search on this dataset.
- Production therefore uses **dense search with HyDE off** (`USE_HYDE=false`, `RETRIEVAL_MODE=dense`). HyDE, hybrid and rerank are implemented behind settings and can be switched on without code changes.
- Many questions are broad and have several valid verses, while the test accepts one expected verse, so absolute scores look low. This measures retrieval, not final answer quality.

### Retrieval experiments

I suspected the scores were too low, so I tested two ideas: embedding only the clean English text, and a stronger embedding model. Neither beat the baseline, so production keeps MiniLM with the original text.

| Set-up | Strict labels: Recall@5 / MRR | Widened labels: Recall@5 / MRR |
| --- | --- | --- |
| MiniLM, original text (production) | 47% / 0.316 | 94% / 0.795 |
| MiniLM, clean English text | 46% / 0.306 | 84% / 0.681 |
| bge-small-en-v1.5, clean text | 36% / 0.237 | 67% / 0.495 |

Strict labels accept the 3 or 4 hand-picked verses per question. Widened labels (`evaluation/rag_dataset_pooled.json`) add verses that an LLM judge approved from pooled search results. The judge is imperfect: a review of 20 approved verses found about 70% genuinely relevant. The widened numbers are therefore a secondary view and the strict labels remain the headline. Both views rank the three set-ups the same way. Looking at the misses showed that many were valid answers missing from the strict list, and that archaic wording ("be careful for nothing" meaning "do not worry") is a real weakness of the embedding model.

Run it yourself:

```bash
cd backend
python -m evaluation.rag_evaluation                       # all six set-ups, strict labels
python -m evaluation.rag_evaluation --limit 20            # quick smoke test
python -m evaluation.rag_evaluation --configs dense,hybrid --dataset evaluation/rag_dataset_pooled.json --tag pooled
python -m evaluation.inspect_misses                       # list the questions that miss, with what was returned
```

HyDE passages are cached per model name in `evaluation/results/hyde_cache.json`, and failed generations are retried and never cached as fake HyDE results.

## Engineering decisions

- **Fit a 512 MB server.** The first deploys crashed on Render with exit status 137 (out of memory) because PyTorch and sentence-transformers were too heavy. Embeddings now run through fastembed and ONNX Runtime, which produce the same MiniLM vectors with far less memory. Models are lazy-loaded on first use. `torch` is only in `requirements-dev.txt`.
- **Grounded answers.** The system prompt restricts the model to the retrieved passages, requires bracketed citations, and tells it to say so when the passages do not address the question.
- **Fail cleanly.** If the LLM fails or returns nothing, the API returns HTTP 503 and saves nothing. Optional steps (HyDE, hybrid) fall back to plain dense search instead of crashing.
- **Protect the API.** CORS allow-list, input limits (message 1 to 1000 characters, history up to 20 items), and a per-IP sliding-window rate limiter (20 requests per minute) that reads `X-Forwarded-For` behind Render's proxy.
- **Secrets stay out of Git.** Keys are environment variables only, and logs record metadata, not user text.

## Project structure

```text
mythverse/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, CORS, /health
│   │   ├── config.py            # environment-driven settings
│   │   ├── routes/chat.py       # POST /chat/
│   │   ├── models/chat_models.py
│   │   ├── services/            # llm.py, formatting.py, groq_client.py, rate_limiter.py
│   │   ├── retriever/book_retriever.py   # embedding, Qdrant search, HyDE, hybrid, rerank
│   │   ├── embeddings/create_embeddings.py   # one-time indexing script
│   │   ├── vectorstore/qdrant_setup.py
│   │   └── database/            # SQLite chat history
│   ├── evaluation/              # questions, pooled labels, evaluation and analysis scripts
│   ├── tests/                   # pytest
│   ├── scripts/                 # download and convert scripture data
│   ├── setup_cloud_indexes.py
│   ├── requirements.txt         # production
│   └── requirements-dev.txt     # adds torch, sentence-transformers, pytest
└── frontend/
    └── src/app/
        ├── page.tsx
        ├── components/          # chat, selection, auth, common
        ├── hooks/               # useChat, useSelection
        ├── services/api.ts      # the only file that calls the backend
        └── types/
```

## Data

Two scriptures are indexed: 31,803 verses in total (701 Bhagavad Gita verses and 31,102 Bible verses).

| Scripture | Source | Records |
| --- | --- | --- |
| Bhagavad Gita | Hugging Face: [Voider22/bhagavad-gita-verses-sanskrit-translations](https://huggingface.co/datasets/Voider22/bhagavad-gita-verses-sanskrit-translations) | 701 |
| Bible | Hugging Face: [DatadudeDev/Bible](https://huggingface.co/datasets/DatadudeDev/Bible) | 31,102 |

The data is stored in the repo under `backend/data/`:

| Scripture | Raw file | Processed file |
| --- | --- | --- |
| Bhagavad Gita | `data/hinduism/raw/gita.jsonl` | `data/hinduism/processed/bhagavad_gita.json` |
| Bible | `data/christianity/raw/bible.csv` | `data/christianity/processed/bible.json` |

**Pipeline**

1. `scripts/download_*.py` download the datasets with the Hugging Face `datasets` library.
2. `scripts/convert_*.py` clean them into structured JSON. The Gita keeps Sanskrit, English translation, meaning, chapter and verse. The Bible keeps book, chapter, verse and text.
3. `app/embeddings/create_embeddings.py` builds one text per verse, creates a 384-dimension dense vector (all-MiniLM-L6-v2) and a BM25 sparse vector, and uploads both to the Qdrant collection `mythverse`. Each point carries `religion`, `book`, `chapter`, `verse`, `reference` and `text`.

The processed files are enough to rebuild the index, so you normally only run `create_embeddings.py`.

## Run locally

**Prerequisites:** Python 3.12, Node.js (LTS), and free accounts for Groq, Qdrant Cloud and Google Cloud (OAuth).

### Backend

```bash
cd backend
python -m venv venv
venv\Scripts\activate            # Windows PowerShell: .\venv\Scripts\Activate.ps1
# macOS / Linux: source venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env             # then fill in the values below
```

One-time data load into Qdrant (builds the collection and its filter indexes):

```bash
python -m app.embeddings.create_embeddings --collection mythverse --overwrite-live
```

`--overwrite-live` is required for the live collection name `mythverse`, as a safety guard. To try a different text or model without touching the live data, build a separate collection, for example `--collection mythverse_test --model BAAI/bge-small-en-v1.5`, then search it by setting `QDRANT_COLLECTION` and `DENSE_MODEL`.

Start the server:

```bash
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/health (expect `{"status":"ok"}`) and http://127.0.0.1:8000/docs.

### Frontend

```bash
cd frontend
npm install
cp .env.example .env.local       # then fill in the values below
npm run dev
```

Open http://localhost:3000.

### Environment variables

**Backend (`backend/.env`)**

| Variable | Example | Purpose |
| --- | --- | --- |
| `GROQ_API_KEY` | your key | LLM access |
| `QDRANT_URL` | cluster URL | Vector database address |
| `QDRANT_API_KEY` | your key | Vector database access |
| `LLM_MODEL` | `openai/gpt-oss-120b` | Answer-writing model |
| `HYDE_MODEL` | `qwen/qwen3.8-27b` | Used only when HyDE is on |
| `USE_HYDE` | `false` | HyDE query expansion |
| `RETRIEVAL_MODE` | `dense` | `dense` or `hybrid` |
| `RERANK` | `false` | Cross-encoder reranking (needs dev requirements) |
| `ALLOWED_ORIGINS` | `http://localhost:3000,https://mythverse-seven.vercel.app` | CORS allow-list |
| `RATE_LIMIT_PER_MINUTE` | `20` | Per-IP limit |
| `QDRANT_COLLECTION` | `mythverse` (default) | Collection to search. Leave unset in production |
| `DENSE_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` (default) | Must match the model that built the collection. Leave unset in production |

**Frontend (`frontend/.env.local`)**

| Variable | Example |
| --- | --- |
| `NEXT_PUBLIC_API_URL` | `http://127.0.0.1:8000` locally, `https://mythverse-backend.onrender.com` in production |
| `NEXTAUTH_URL` | `http://localhost:3000` |
| `NEXTAUTH_SECRET` | a long random string |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | from Google Cloud |

`NEXT_PUBLIC_` values are baked in at build time, so redeploy after changing them.

## Tests

```bash
cd backend
python -m pytest
```

26 tests cover request validation, text cleaning and formatting, citation context building, reranking order, and the rate limiter.

## Deployment

- **Backend:** Render web service using the native Python runtime. Root directory `backend`, build command `pip install -r requirements.txt`, start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Set the backend environment variables above in Render.
- **Frontend:** Vercel project with `NEXT_PUBLIC_API_URL` pointing at the Render URL, plus the NextAuth and Google variables.
- **Vector database:** Qdrant Cloud. Free clusters are deleted after a period of inactivity, so if the cluster disappears, create a new one and re-run the two indexing commands.
- Pushing to `main` triggers a redeploy.

## Known limitations and next steps

- SQLite on Render's free tier is ephemeral, so chat history resets on redeploy. Next step: Postgres.
- The rate limiter is in memory, so it is per instance. Next step: Redis.
- Retrieval is fair, not great. The Gita contains no verses on many modern topics, so answers use the closest principle. Next steps: a stronger embedding model such as bge-small, cleaner Gita text (some verses have empty translations), a larger evaluation set with several valid verses per question, and answer-quality evaluation.
- Stream answers to the browser for better perceived speed.
