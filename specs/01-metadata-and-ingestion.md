# Spec 01: Structure-Aware Ingestion & Enriched Metadata Schema

## 1. Objective
Upgrade MythVerse's verse ingestion pipeline and retrieval filters so every Bhagavad Gita and Bible verse is indexed with a clean, consistent, structure-aware metadata schema (`text_source`, `religion`, `book`, `sub_book`, `chapter`, `verse`, `reference`, `themes`), backed by Qdrant payload indexes for deterministic filtering.

## 2. Why This Matters
- Today, `create_embeddings.py` stores `religion`, `book`, `chapter`, `verse`, and (for Bible only) `reference`.
- Bible sub-books (e.g., `Genesis`, `Psalms`, `Matthew`) are trapped inside the `reference` string (`"Matthew 5:9"`) and cannot be filtered deterministically.
- `chapter` is not indexed in Qdrant, and there is no `text_source` or `themes` metadata.
- Adding these fields lets users run deterministic filtered queries (e.g., *"Only Gita Chapter 2"*, *"Only Matthew"*, or *"verses tagged with duty/dharma"*) without vector search ever leaking passages from the wrong text.

## 3. Concepts to Learn First
- **Structure-Aware Chunking vs. Fixed-Size Chunking:** [Pinecone — Chunking Strategies](https://www.pinecone.io/learn/chunking-strategies/)
- **Qdrant Payload Filtering & Keyword/Integer Indexes:** [Qdrant — Filtering Documentation](https://qdrant.tech/documentation/concepts/filtering/)

## 4. Files to Modify / Create
- **Create:** `backend/app/embeddings/metadata_enrichment.py` — Pure helper functions to parse `sub_book`, normalize `text_source`, normalize `chapter`/`verse` to `int`, and assign lightweight keyword-based `themes` tags.
- **Modify:** `backend/app/embeddings/create_embeddings.py` — Attach enriched metadata to every Qdrant point and create payload indexes for `text_source`, `religion`, `book`, `sub_book`, `chapter`, and `themes`.
- **Modify:** `backend/app/models/chat_models.py` — Add optional filter fields (`sub_book`, `chapter`, `theme`) to `ChatRequest` and enriched fields (`text_source`, `sub_book`, `themes`) to `SourceMetadata`.
- **Modify:** `backend/app/retriever/book_retriever.py` — Update `_build_filter()` and `search_book()` to accept optional `sub_book`, `chapter`, and `theme` filters while remaining 100% backward-compatible with existing `(religion, book)` calls.
- **Modify:** `backend/app/routes/chat.py` & `backend/app/services/llm.py` — Pass optional filter parameters through to `search_book()`.
- **Create:** `backend/tests/test_metadata_enrichment.py` — Unit tests for `sub_book` extraction, `text_source` mapping, theme tagging, and filter construction.

## 5. Detailed Requirements

### 5.1 Canonical Payload Schema
Every Qdrant point payload MUST contain:
```python
{
    "text": str,             # Existing stored text template (keeps passage_for_display working)
    "text_source": str,      # "bhagavad_gita" | "bible"
    "religion": str,         # "Hinduism" | "Christianity"
    "book": str,             # "Bhagavad Gita" | "Bible"
    "sub_book": str,         # "Bhagavad Gita" for Gita; parsed Bible book e.g. "Genesis", "1 Corinthians", "Matthew"
    "chapter": int,          # Integer chapter number
    "verse": int,            # Integer verse number
    "reference": str,        # Canonical display ref, e.g. "Bhagavad Gita 2:47" or "Matthew 5:9"
    "themes": list[str],     # 0 or more canonical theme tags, e.g. ["duty", "action", "detachment"]
}
```

### 5.2 Sub-book Parsing (`metadata_enrichment.py`)
- Write `extract_bible_sub_book(reference: str) -> str`:
  - `"Genesis 1:1"` -> `"Genesis"`
  - `"1 Corinthians 13:4"` -> `"1 Corinthians"`
  - `"Song of Solomon 2:1"` -> `"Song of Solomon"`
  - Handle whitespace cleanly; fallback to `"Bible"` if unparseable.
- Write `assign_themes(text: str) -> list[str]`:
  - Deterministic, fast keyword/lexicon tagger (zero LLM calls so ingesting 31,803 verses stays fast!) covering core scripture themes: `duty`, `love`, `peace`, `forgiveness`, `wisdom`, `faith`, `suffering`, `anger`, `detachment`, `humility`, `truth`, `death`.
  - Return a sorted, deduplicated list of matching theme strings.

### 5.3 Qdrant Payload Indexes (`create_embeddings.py`)
Create payload indexes on:
- `text_source` (`KEYWORD`)
- `religion` (`KEYWORD`)
- `book` (`KEYWORD`)
- `sub_book` (`KEYWORD`)
- `themes` (`KEYWORD`)
- `chapter` (`INTEGER`)

Also ensure `create_embeddings.py` uses deterministic UUIDv5 point IDs (e.g., `uuid.uuid5(uuid.NAMESPACE_DNS, f"{text_source}:{reference}")`) instead of random `uuid.uuid4()` so re-running ingestion is idempotent!

### 5.4 Deterministic Metadata Filtering (`book_retriever.py`)
Update `_build_filter`:
```python
def _build_filter(
    religion: str | None = None,
    book: str | None = None,
    *,
    text_source: str | None = None,
    sub_book: str | None = None,
    chapter: int | None = None,
    theme: str | None = None,
) -> models.Filter | None:
```
- Only append `FieldCondition` for fields that are not `None`.
- If `theme` is provided, match against the `themes` keyword array (`MatchValue(value=theme.lower())`).
- Update `_to_result()` to include `text_source`, `sub_book`, and `themes` in `metadata`.

## 6. Acceptance Criteria
- [ ] `metadata_enrichment.py` cleanly parses multi-word and numbered Bible books (`1 John`, `2 Kings`, `Song of Solomon`).
- [ ] `create_embeddings.py` generates deterministic UUIDv5 IDs and creates all 6 payload indexes.
- [ ] `ChatRequest` accepts optional `sub_book`, `chapter` (`ge=1`), and `theme` fields without breaking existing frontend payloads.
- [ ] Existing 26 tests still pass, plus new unit tests in `backend/tests/test_metadata_enrichment.py` pass.

## 7. Verification Steps
```bash
cd backend
python -m pytest
```
*(Optional, once Qdrant is running in Spec 06 or against a test collection)*:
```bash
python -m app.embeddings.create_embeddings --collection mythverse_v2 --text clean
```
