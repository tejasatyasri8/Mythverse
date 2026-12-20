# Spec 07: Automated Retrieval & Citation Evaluation Harness

## 1. Objective
Upgrade `backend/evaluation/` into a complete, reproducible **RAG Evaluation Harness** that measures both:
1. **Retrieval Quality** (`Recall@1`, `Recall@3`, `Recall@5`, `Recall@10`, `MRR`) across `dense`, `hybrid`, and `hybrid+rerank` using the new ONNX cross-encoder & enriched collection.
2. **Generation Grounding / Citation Accuracy** (`citation_evaluation.py`) over a curated benchmark set of 30–50 questions, measuring **Raw Citation Accuracy** (before verifier), **Verified Citation Accuracy** (after verifier), **Hallucinated Citation Rate**, and **Citation Coverage** (% of answers that cite at least one verified verse).

## 2. Why This Matters
- Your resume states: *"Implemented an automated retrieval evaluation harness (Recall@5, MRR) over a curated benchmark set"* and your blueprint adds *"measuring Recall@K / MRR and citation accuracy—this gives you real, defensible numbers on your resume."*
- Today, `rag_evaluation.py` only evaluates retrieval (and used the old `sentence-transformers` reranker). There is **zero** citation accuracy evaluation.
- Running this harness after Specs 01–06 gives you real, fresh, honest numbers to put in `README.md` and defend confidently in interviews!

## 3. Concepts to Learn First
- **Recall@K and Mean Reciprocal Rank (MRR):** [Pinecone — Offline Evaluation Measures](https://www.pinecone.io/learn/offline-evaluation/)

## 4. Files to Create / Modify
- **Modify:** `backend/evaluation/rag_evaluation.py` — Ensure compatibility with Spec 01/02 (`TextCrossEncoder`, local Docker Qdrant URL, clean `--configs dense,hybrid,dense+rerank,hybrid+rerank`).
- **Create:** `backend/evaluation/citation_evaluation.py` — End-to-end groundedness & citation accuracy evaluation script:
  - Loads a deterministic curated subset of 30–50 questions (balanced 50/50 Bhagavad Gita & Bible) from `rag_dataset.json` (configurable via `--limit 40` and `--seed 42`).
  - Runs the full RAG pipeline (`search_book` -> LLM -> `verify_citations(..., strip_unverified=False)` to inspect raw LLM behavior, and `strip_unverified=True` to verify post-guardrail safety).
  - Computes:
    - `total_questions`
    - `answers_with_citations_pct` (% of answers containing ≥1 verified citation)
    - `raw_citation_accuracy` (verified citations / total LLM-generated citations before stripping)
    - `hallucinated_answer_rate_raw` (% of answers where the raw LLM hallucinated ≥1 unretrieved verse)
    - `post_verifier_hallucination_rate` (must be `0.0%` after `verify_citations` strips unverified refs!)
    - `avg_latency_ms`
  - Writes reproducible Markdown (`evaluation/results/citation_eval.md`) and JSON (`evaluation/results/citation_eval.json`) reports with per-question breakdown.
- **Create:** `backend/evaluation/run_benchmark.py` — Single CLI entrypoint that runs retrieval eval + citation eval (or either via flags `--retrieval-only`, `--citation-only`, `--limit N`) and prints a unified summary table ready to paste into `README.md`.
- **Create:** `backend/tests/test_evaluation_metrics.py` — Unit tests for the metric math (`recall@k`, `mrr`, `citation_accuracy`, `hallucinated_answer_rate`) so the benchmark numbers are provably bug-free!

## 5. Detailed Requirements

### 5.1 Metric Definitions (Must Be Tested in `test_evaluation_metrics.py`)
- **Recall@K:** Fraction of questions where at least one expected reference appears in the top `K` retrieved results.
- **MRR:** Mean of $1 / \text{rank}$ across all questions, where $\text{rank}$ is the 1-based position of the first matching expected reference (0 if no match in top `K`).
- **Raw Citation Accuracy:** $\frac{\sum \text{verified citations}}{\sum (\text{verified} + \text{unverified citations})}$ across all evaluated answers.
- **Post-Verifier Hallucination Rate:** Percentage of final user-facing answers containing any unverified citation (asserted to be `0.0%`).

### 5.2 Rate-Limit Friendly Execution
- Groq free tier has per-minute token limits. `citation_evaluation.py` MUST support `--delay 1.5` (seconds between LLM calls) and automatic exponential backoff on HTTP 429, plus saving intermediate progress so a rate limit never wastes completed questions.

## 6. Acceptance Criteria
- [ ] `python -m evaluation.rag_evaluation --configs dense,hybrid,hybrid+rerank --limit 20` runs cleanly against the local Docker Qdrant instance.
- [ ] `python -m evaluation.citation_evaluation --limit 30` runs cleanly and generates `evaluation/results/citation_eval.md` and `.json`.
- [ ] `python -m evaluation.run_benchmark --limit 10` runs both suites and prints a clean summary table.
- [ ] `backend/tests/test_evaluation_metrics.py` passes all metric calculation tests.

## 7. Verification Steps
```bash
cd backend
python -m pytest tests/test_evaluation_metrics.py -v
python -m evaluation.run_benchmark --retrieval-only --configs dense,hybrid,hybrid+rerank --limit 20
python -m evaluation.citation_evaluation --limit 30
```
