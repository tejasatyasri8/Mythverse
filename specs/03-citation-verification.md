# Spec 03: Strict Verse-Level Citation Verification Engine

## 1. Objective
Build a programmatic **Citation Verification Engine** (`backend/app/services/citation_verifier.py`) that parses every inline scripture citation from the LLM's generated answer, verifies each citation against the exact verses retrieved from Qdrant, flags or strips hallucinated references, and returns a structured `CitationReport` in every API response.

## 2. Why This Matters
- Right now, `SYSTEM_MESSAGE` in `services/llm.py` asks the LLM to cite retrieved verses, **but no Python code checks whether the LLM obeyed**.
- If the LLM hallucinates `[John 3:16]` or `[Bhagavad Gita 18:66]` when those verses were **not** in the retrieved top-5 context, MythVerse currently serves that hallucinated reference to the user as fact.
- A deterministic post-generation verifier gives you a concrete, interview-ready hallucination guardrail and enables automated **Citation Accuracy** metrics in Spec 07.

## 3. Concepts to Learn First
- **Python Regular Expressions (`re`):** [Python Official Regex HOWTO](https://docs.python.org/3/howto/regex.html)
- **Reducing Hallucinations & Grounded Citations in RAG:** [Anthropic — Reduce Hallucinations](https://docs.anthropic.com/en/docs/test-and-evaluate/strengthen-guardrails/reduce-hallucinations)

## 4. Files to Create / Modify
- **Create:** `backend/app/services/citation_verifier.py` — Pure, stateless citation extraction, normalization, verification, and sanitization module.
- **Modify:** `backend/app/models/chat_models.py` — Add `CitationReport` Pydantic model and include `citations: CitationReport | None = None` on `ChatResponse`.
- **Modify:** `backend/app/services/llm.py` — Run `verify_citations(answer, sources)` before returning from `generate_response()`.
- **Modify:** `backend/app/routes/chat.py` — Return `citations` in `ChatResponse`.
- **Create:** `backend/tests/test_citation_verifier.py` — Thorough unit tests covering valid citations, shorthand aliases (`[Gita 2.47]`, `[Psalm 23:1]`), hallucinated citations, mixed valid/invalid answers, and zero-citation answers.

## 5. Detailed Requirements

### 5.1 Supported Citation Formats & Normalization
The verifier MUST extract bracketed inline references such as:
- `[Bhagavad Gita 2:47]` or `[Bhagavad Gita 2.47]`
- `[Gita 2:47]` or `[Gita 2.47]` (alias normalized to `bhagavad gita 2:47`)
- `[Genesis 1:1]`, `[Matthew 5:9]`, `[1 Corinthians 13:4]`, `[Song of Solomon 2:1]`
- `[Psalm 23:1]` / `[Psalms 23:1]` (normalized to `psalms 23:1`)
- Comma/semicolon grouped citations inside brackets like `[Matthew 5:9, Genesis 1:1]` (optional nice-to-have: split on `,` / `;` inside brackets).

Implement:
```python
def normalize_reference(ref: str) -> str:
    """Normalize a scripture reference for deterministic matching.
    - Lowercase, collapse whitespace
    - Replace chapter.verse dot notation (e.g. '2.47') with colon ('2:47')
    - Expand 'gita ' -> 'bhagavad gita '
    - Normalize singular 'psalm ' -> 'psalms '
    """
```

### 5.2 Verification Logic & Return Schema
```python
class CitationReport(BaseModel):
    verified: list[str] = Field(default_factory=list)
    unverified: list[str] = Field(default_factory=list)
    total_cited: int = 0
    citation_accuracy: float = 1.0  # verified / total_cited (1.0 if total_cited == 0)
    has_hallucinations: bool = False
```
Write `verify_citations(answer: str, sources: list[dict], *, strip_unverified: bool = True) -> tuple[str, CitationReport]`:
1. Build a lookup map `{normalize_reference(src["metadata"]["reference"]): src["metadata"]["reference"]}` from the retrieved `sources`.
2. Extract all bracketed citation candidates from `answer` that match a scripture reference pattern (`<Book Name> <chapter>[:.]<verse>`). Ignore non-citation brackets like `[Note]` or `[1]`.
3. For each extracted citation:
   - If its normalized form is in the retrieved lookup map -> add its canonical reference to `verified` (deduplicated, preserving order).
   - Otherwise -> add the raw citation text to `unverified`.
4. If `strip_unverified=True` and `unverified` is non-empty:
   - Replace each unverified bracketed citation in `answer` with `[unverified citation removed]` (or remove cleanly without leaving ugly double spaces) AND append a brief transparency note if needed, OR cleanly strip the fabricated bracket so the user never sees a fake verse reference. *(Prefer stripping the fabricated bracket cleanly and logging a warning so `has_hallucinations=True` and `unverified=[...]` capture the exact hallucinated reference for UI/evals!)*
5. Compute:
   - `total_cited = len(verified) + len(unverified)`
   - `citation_accuracy = round(len(verified) / total_cited, 4) if total_cited > 0 else 1.0`
   - `has_hallucinations = len(unverified) > 0`

### 5.3 Integration into `llm.py` and `chat.py`
- In `generate_response()`:
  - For greetings or empty-retrieval replies, return `citations: CitationReport().model_dump()`.
  - After `_ask_llm(messages)`, call `verified_answer, report = verify_citations(raw_answer, sources)`.
  - Log a warning whenever `report.has_hallucinations` is `True` (logging only the count/references, never user text).
  - Return `{"answer": verified_answer, "sources": sources, "citations": report.model_dump()}`.

## 6. Acceptance Criteria
- [ ] `[Bhagavad Gita 2:47]` and `[Gita 2.47]` both match retrieved source `"Bhagavad Gita 2:47"`.
- [ ] `[Psalm 23:1]` matches retrieved source `"Psalms 23:1"`.
- [ ] Any citation NOT present in `sources` is caught in `unverified`, sets `has_hallucinations=True`, lowers `citation_accuracy`, and is stripped from `answer`.
- [ ] `POST /chat/` returns `reply`, `sources`, and `citations`.
- [ ] All existing tests + `backend/tests/test_citation_verifier.py` pass.

## 7. Verification Steps
```bash
cd backend
python -m pytest tests/test_citation_verifier.py -v
python -m pytest
```
