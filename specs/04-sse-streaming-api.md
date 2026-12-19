# Spec 04: Grounded SSE Token Streaming API (+ Frontend Wiring)

## 1. Objective
Add a **Server-Sent Events (SSE)** streaming endpoint `POST /chat/stream` to FastAPI that retrieves sources, streams LLM tokens live from Groq as they are generated, strips `<think>...</think>` blocks on the fly, runs strict verse-level citation verification upon completion, and emits structured SSE events. Optionally wire the Next.js frontend to consume the stream progressively.

## 2. Why This Matters
- Standard `POST /chat/` forces the user to wait for the entire LLM response before seeing the first word.
- SSE (`text/event-stream`) dramatically improves Time-To-First-Token (TTFT) and is the industry-standard pattern for production LLM APIs.
- Keeping `POST /chat/` intact guarantees backward compatibility while `POST /chat/stream` unlocks real-time streaming.

## 3. Concepts to Learn First
- **Server-Sent Events (SSE) Protocol:** [MDN — Using Server-Sent Events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server_sent_events)
- **FastAPI `StreamingResponse`:** [FastAPI — Custom Response / StreamingResponse](https://fastapi.tiangolo.com/advanced/custom-response/#streamingresponse)
- **Groq Streaming Completions:** [Groq Docs — Streaming](https://console.groq.com/docs/text-chat#streaming)

## 4. Files to Create / Modify
- **Create:** `backend/app/services/streaming.py` — SSE formatting helper (`format_sse(event, data)`) and a stateful `ThinkTagFilter` that cleanly drops `<think>...</think>` chunks even when tags are split across multiple streamed tokens!
- **Modify:** `backend/app/services/llm.py` — Refactor prompt/context building into a shared helper (`prepare_chat_context(...)`) and add `stream_response(...)` generator yielding structured events using `client.chat.completions.create(..., stream=True)`.
- **Modify:** `backend/app/routes/chat.py` — Add `POST /chat/stream` returning `StreamingResponse(..., media_type="text/event-stream")` with proper headers (`Cache-Control: no-cache`, `Connection: keep-alive`, `X-Accel-Buffering: no`) and rate limiting. Save chat history to SQLite only after a successful stream finishes.
- **Modify (Frontend):** `frontend/src/app/services/api.ts` & `frontend/src/app/hooks/useChat.ts` — Add `streamChatMessage()` using `fetch` + `ReadableStream` reader to render tokens progressively and display sources/citations.
- **Create:** `backend/tests/test_streaming.py` — Unit tests for `format_sse` and `ThinkTagFilter` (including split `<thi` + `nk>...` tokens!).

## 5. Detailed Requirements

### 5.1 SSE Event Protocol
Every SSE frame MUST follow standard SSE wire format:
```text
event: <event_name>\n
data: <json_payload>\n\n
```
Event sequence for a normal request:
1. `event: sources` -> `{"sources": [...]}` (emitted immediately after Qdrant retrieval + rerank, BEFORE the first LLM token so the UI can show retrieved verses right away!)
2. `event: token` -> `{"text": "<chunk>"}` (emitted repeatedly as Groq streams tokens; empty chunks skipped)
3. `event: citations` -> `{"verified": [...], "unverified": [...], "total_cited": N, "citation_accuracy": 1.0, "has_hallucinations": false, "verified_reply": "..."}` (emitted right after the LLM finishes, with `verified_reply` containing the sanitized answer if any unverified citation was stripped)
4. `event: done` -> `{"cached": false}` (signals clean end of stream)
5. On failure mid-stream: `event: error` -> `{"detail": "..."}` (so clients never hang on a half-closed stream).

### 5.2 Streaming `<think>` Tag Filter (`backend/app/services/streaming.py`)
Reasoning models sometimes emit `<think>...</think>` across arbitrary token boundaries (e.g., `"<thi"`, `"nk>reasoning"`, `"</th"`, `"ink>Actual answer"`).
Implement a small stateful `ThinkTagFilter` class:
- `feed(chunk: str) -> str`: buffers potential partial `<think>` / `</think>` prefixes at chunk boundaries, discards everything inside `<think>...</think>`, and yields only visible answer text.
- `flush() -> str`: flushes any remaining safe buffered text when the stream ends.

### 5.3 Shared Context Preparation (`backend/app/services/llm.py`)
Extract a helper `_retrieve_and_build_messages(...)` used by BOTH `generate_response()` and `stream_response()` so single-mode and compare-mode prompt logic is never duplicated.

### 5.4 Route Implementation (`backend/app/routes/chat.py`)
- Endpoint: `@router.post("/stream", dependencies=[Depends(enforce_rate_limit)])`
- Validate `single` and `compare` mode fields identically to `POST /chat/` (raising HTTP 400 *before* starting the stream).
- Return `StreamingResponse(event_generator(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})`.
- Save `ChatHistory` rows only when generation succeeds cleanly.

## 6. Acceptance Criteria
- [ ] `POST /chat/stream` returns `Content-Type: text/event-stream` and streams `sources`, `token`, `citations`, and `done` events in order.
- [ ] `ThinkTagFilter` correctly removes `<think>...</think>` even when split across single-character chunks.
- [ ] Citation verification runs at the end of every streamed response and emits the `citations` event.
- [ ] Existing `POST /chat/` endpoint continues to work unchanged.
- [ ] All unit tests (including `test_streaming.py`) pass.

## 7. Verification Steps
```bash
cd backend
python -m pytest tests/test_streaming.py -v
python -m pytest
```
Manual curl test (when server is running):
```bash
curl -N -X POST http://127.0.0.1:8000/chat/stream \
  -H "Content-Type: application/json" \
  -d '{"session_id":"test-1","message":"What does the Gita say about duty?","mode":"single","religion":"Hinduism","holy_book":"Bhagavad Gita"}'
```
