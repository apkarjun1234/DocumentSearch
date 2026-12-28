# AI Chat architecture assessment and verification record

Date: 2026-12-28. Scope: DocuVault AI Chat (frontend, backend, PostgreSQL schema, Ollama integration, hybrid retrieval/RAG, citations, tests).

## 1. Existing AI Chat architecture (baseline before this work)

The repository already contained a working vertical slice rather than a mock:

- `backend/app/chat/routes.py`: conversation CRUD, paged message reads, SSE streaming via `POST /api/v1/chat/conversations/{id}/messages`, hybrid retrieval through `execute_search` with `record_history=False`, `[S#]` citation filtering, and source persistence.
- `backend/app/chat/provider.py`: async HTTPX Ollama client with streaming.
- `backend/app/chat/model.py` and `backend/alembic/versions/0009_ai_chat.py`: `chat_conversations`, `chat_messages`, `chat_message_sources`.
- `backend/app/main.py`: chat router, per-conversation lock, generation semaphore, Ollama provider lifecycle.
- `frontend/src/features/chat/ChatPage.tsx`: compact prototype chat page with an SSE reader, minimal sidebar, message list, and source preview.

Gaps found in the baseline audit:

| Status | Area | Evidence |
| --- | --- | --- |
| PARTIALLY COMPLETE | Frontend chat page | Prototype `ChatPage.tsx`: fragile `\n\n`-only SSE parsing, no sidebar search/grouping/rename/delete, no copy/retry/regenerate/stop, no message timestamps, no conversation pagination, no URL/localStorage selection, no per-conversation drafts, forced bottom scroll, citations opened raw preview URLs instead of `DocumentPreviewDialog`. |
| PARTIALLY COMPLETE | Generation lifecycle | No `/cancel`, `/retry`, `/regenerate`, or `/sources` endpoints; retrieval ran before SSE started, so clients had no early `message_id` or cancel handle; no request idempotency. |
| NEEDS IMPROVEMENT | Context budget | `chat_history_max_messages` bounded count only, not characters; no combined prompt budget. |
| NEEDS IMPROVEMENT | Source metadata | `document_format` and `section_name` were not persisted; source excerpts were unbounded per chunk. |
| BROKEN | Reasoning leakage | Qwen3 emitted internal analysis before the answer; the old provider did not hold unclassified leading output until a `</think>` boundary, so internal reasoning was streamed and persisted as the answer. |
| NOT IMPLEMENTED | Structured gap report | No Phase 10 assessment, verification record, or roadmap existed. |

## 2. Current frontend implementation

`frontend/src/features/chat/ChatPage.tsx` is now a stateful conversation workspace:

- Collapsible desktop sidebar and mobile `Drawer`, conversation search with debounce, Today / Yesterday / Previous 7 days / Older grouping, rename dialog, delete confirmation, clear-all confirmation, "Load more conversations" pagination (100/page), active highlighting, and per-conversation drafts.
- Active conversation ID restored from `?conversation=` or `localStorage` and written back with `history.replaceState` so refresh and navigation preserve selection.
- `parseSseBlock` handles `event:`/`data:` blocks, CRLF, multi-line JSON, and malformed packets (ignored safely); incremental reader handles partial chunks and trailing unterminated events.
- Progressive assistant rendering, stage indicator (`retrieval_started`, `retrieval`, `generation_started`), typing indicator, stop button, retry/regenerate/copy buttons, per-message timestamps, auto-scroll only when near bottom, earlier-message pagination that preserves scroll offset, and race guards for switching conversations (`loadSequence`, `activeRef`).
- `ReactMarkdown` + `remark-gfm` for headings/lists/tables/code, copy-code button, `[S#]` citation links to in-response source cards, clickable sources opening `DocumentPreviewDialog` at the recorded page.
- Status banner and disabled input for disabled/unavailable Ollama or missing model; snackbar errors for failed requests.

## 3. Current backend implementation

`backend/app/chat/routes.py` is a thin HTTP boundary around `execute_search` and `OllamaProvider`:

- Request lifecycle: `POST /conversations/{id}/messages` acquires a per-conversation async lock, validates the conversation and `request_id` idempotency, persists the user message and a `generating` assistant row, then returns `StreamingResponse` with SSE events `created`, `retrieval_started`, `retrieval`, `generation_started`, `delta`, `completed`, `cancelled`, `failed`.
- Retrieval: `retrieval_query()` augments short follow-ups with the prior user question, `execute_search(SearchRequest(mode="hybrid", page_size=rag_top_k, chunk_limit=3, record_history=False))` restricts results to Ready documents. `_source_context()` deduplicates `(document_id, chunk_id)`, caps at `rag_top_k` and `rag_max_context_chars`, and assigns `[S1]…[S#]` identifiers.
- Prompt: system message treats document excerpts as untrusted data, states history resolves intent but is not factual evidence, forbids unsupported inference about recency/authority, and requires `[S#]`-only citations; `bounded_history()` limits messages and characters; `/no_think` plus `think: false` suppress Qwen reasoning.
- Citation safety: `filter_citation_fragment()` buffers `[S…]` across tokens and strips fabricated identifiers before either SSE emission or persistence; persisted content equals the exact emitted delta concatenation.
- Terminal states: `completed`, `cancelled` (via `/messages/{id}/cancel` setting an `asyncio.Event` that races provider/retrieval calls), and `failed` are persisted with execution time, model, sources, and error message; `asyncio.CancelledError` persists a cancelled partial response.
- Retry/regenerate: `/messages/{id}/retry` and `/regenerate` reuse the original user turn, require the target to be the latest assistant message, create a new assistant version with `parent_message_id`, and never duplicate the user message.
- Greetings/thanks are answered without retrieval; empty retrieval produces a clear insufficient-evidence answer without calling Ollama.
- Conversation/message endpoints: create, list/filter/paginate, detail (newest 100 messages plus offset), rename, delete one/clear all (reject while generating), paged `/messages`, and `/messages/{id}/sources`.
- `backend/app/chat/provider.py`: `ReasoningFilter` discards `<think>…</think>` and unmarked preamble before an orphan `</think>` boundary; `OllamaProvider` checks `/api/tags`, exposes `status()`, and streams `/api/chat` with configurable `num_ctx`, `num_predict`, temperature, keep-alive, and timeout; credentials are not logged.

## 4. Database schema and migration

- `backend/app/chat/model.py`: `ChatConversation` (id, title, model, created/updated/last_message_at), `ChatMessage` (id, conversation FK cascade, request_id, parent_message_id self-FK SET NULL, role, content, status, model, execution_time_ms, error_message, timestamps, sources relationship), `ChatMessageSource` (message FK cascade, document_id, chunk_id, source_identifier, document_name, document_format, page_number, section_name, source_excerpt, relevance_score, source_order, created_at).
- `backend/alembic/versions/0012_chat_message_actions.py` (`0012_chat_actions`, on `0011_history_groups`) adds `request_id`, `parent_message_id`, unique `(conversation_id, request_id)`, `document_format`, and `section_name` additively. `alembic current` reports `0012_chat_actions (head)`.
- No data was reset; existing conversations, messages, documents, and search history were preserved.

## 5. Document retrieval, RAG, and citations status

| Status | Item | Evidence |
| --- | --- | --- |
| COMPLETE | Ready-document hybrid retrieval with startup fallback | `routes.py` calls `execute_search` with `record_history=False`, waits up to 20 s for `embedding_status == "ready"`, and falls back to `mode="keyword"` while loading or failed; `retrieval_mode` is emitted in the SSE `retrieval` event. Integration tests assert `record_history is False` and keyword fallback (`test_chat_schemas.py`). |
| COMPLETE | Bounded context and source cap | `_source_context` (`routes.py:382-412`) deduplicates chunks, enforces `rag_top_k` and `rag_max_context_chars`; `bounded_history` (`routes.py:155-166`) caps history messages/chars. |
| COMPLETE | Grounded prompt and insufficient-evidence behavior | `routes.py:650-678,641-645`; no invented facts/citations; empty retrieval never calls the model. |
| COMPLETE | Citation validation and source persistence | `filter_citation_fragment` (`routes.py:99-122`), `persist_terminal_message` (`routes.py:415-466`), `MessageBlock` (`ChatPage.tsx:478-513`); tests in `test_chat_schemas.py:83-93,156-231`. |
| COMPLETE | Clickable citations to document preview | `ChatPage.tsx:351-361,478-503` opens `DocumentPreviewDialog` with `page`; source cards display name, format, page, section, excerpt, and identifier. |
| PARTIALLY COMPLETE | Follow-up context resolution | `retrieval_query` (`routes.py:169-176`) rewrites only short follow-ups using the previous user question; no LLM query-rewrite step. Section headings are null because the index stores no section metadata. |
| NEEDS IMPROVEMENT | Context budget accuracy | Bounded by characters and message count, not tokenizer count; no shared budget between prompt, history, excerpts, and output tokens. |

## 6. Feature status classification

| Status | Feature | Files / evidence |
| --- | --- | --- |
| COMPLETE | Conversation persistence, CRUD, search, pagination, auto-title, rename, delete confirmation | `routes.py:211-331`, `ChatPage.tsx:405-429`, `test_chat_schemas.py:234-270` |
| COMPLETE | Send message, SSE streaming, progressive rendering, stage/typing indicators, stop/cancel | `routes.py:469-776,852-858`, `ChatPage.tsx:231-343`, `test_chat_schemas.py:96-153` |
| COMPLETE | Retry, regenerate, idempotency, cancellation partial persistence | `routes.py:789-849`, `test_chat_schemas.py:281-341`, `ChatPage.tsx:338-349` |
| COMPLETE | Source snapshots, validated `[S#]` citations, clickable preview | `routes.py:382-466,861-871`, `ChatPage.tsx:351-361,478-513` |
| COMPLETE | Bounded history window, untrusted-excerpt prompt, prompt injection defense | `routes.py:155-166,650-678` |
| COMPLETE | Ollama health/model status, reasoning suppression, configurable parameters, modular provider | `provider.py`, `config.py`, `routes.py:196-208`, `test_chat_provider.py` |
| COMPLETE | Markdown, tables, code copy, message copy, timestamps, auto-scroll guard, older-message pagination | `ChatPage.tsx:443-455,478-520` |
| PARTIALLY COMPLETE | Follow-up query rewriting and section-level source headings | `routes.py:169-176,402` (no index section field) |
| PARTIALLY COMPLETE | Live browser verification of responsive/chat interactions | Automatic checks passed; manual browser workflows remain outstanding |
| NOT IMPLEMENTED | Per-user authorization / RBAC | Single-user loopback MVP by design (`docs/PROJECT.md`, `docs/ARCHITECTURE.md`) |
| NOT IMPLEMENTED | Syntax highlighting in code blocks | Plain monospace copyable blocks (`ChatPage.tsx:487-488`) |
| NOT IMPLEMENTED | Tokenizer-accurate prompt budgeting and LLM query rewrite | Character/word heuristics (`routes.py:155-176`) |
| NEEDS IMPROVEMENT | Local CPU generation latency | Observed TTFT 141,904.8 ms / total 157,736.0 ms for a 6-source Qwen3-4B answer |

## 7. Verification results (2026-12-28)

- Backend: `ruff check app tests` passed; `python -m pytest -q` passed **76 tests**.
- Frontend: `npm run lint` passed; `npm run build` (`tsc --noEmit && vite build`) passed (existing Vite >500 kB chunk warning remains).
- Migration: `alembic current` = `0012_chat_actions (head)`.
- Live service health: `/api/v1/health` = `ready` (PostgreSQL, OpenSearch, embedding and rerank models ready); `/api/v1/chat/status` = `enabled: true, available: true, model_available: true, model: qwen3:4b`; OpenAPI exposes all eight chat endpoints.
- Integrated live RAG check with the updated provider and real indexed passages: 7 retrieved documents, 6 chat sources including `leave_policy.pdf`; grounded answer cited `[S1]`, `[S2]` and distinguished `[S4]` without unsupported chronology; no reasoning-channel prefix leaked; accumulated SSE delta text exactly matched the `completed` event and persisted assistant content (`status: completed`); temporary conversation cleaned up (HTTP 204). TTFT 141,904.8 ms, total 157,736.0 ms on local CPU.
- Startup 503 fix verified: `/chat/status` now reports `embedding_status`; chat waits briefly for embedding readiness and falls back to keyword retrieval instead of failing with `503 model_loading`, and the UI shows the active retrieval mode. Removing `/no_think` and raising the default `AI_MAX_OUTPUT_TOKENS` to 2,048 fixed the analysis-only output observed for "Summarize the employee leave policy." on the same 6-source hybrid context; the live rerun produced a clean grounded Markdown answer with `[S#]` citations in 227.6 s on local CPU.
- Generator-close fix verified: `await_or_stop` now cancels and fully awaits its pending operation on every exit path, and `stream.aclose()` tolerates an interrupted close; regression tests cover outer task cancellation and client disconnect. A live cancel after the first SSE delta returned `202`, emitted `cancelled`, persisted `cancelled` with no error, and left no provider-cleanup errors in the backend log.
- Earlier live checks documented in `docs/PROGRESS.md`: retrieval failure persisted once with idempotency 409, cancelled partial response persisted on aborted stream, invalid UUID returned 422, and Alembic migrations applied additively.

## 8. Prioritized roadmap

1. **Foundation (done)** — additive migration, typed schemas, provider, cancellation/retry/regenerate, citation validation, bounded context.
2. **ChatGPT-like UI (done)** — sidebar management, streaming workspace, source citations and preview, message actions, responsive layout, selection persistence.
3. **Verification (done with noted limits)** — unit/integration tests, lint/typecheck/build, live grounded SSE check; manual browser interaction and responsive accessibility checks remain.
4. **Next improvements (optional)** — manual browser end-to-end pass across desktop/tablet/mobile; section-heading metadata in the index; tokenizer-aware prompt budget; LLM-based follow-up query rewrite; syntax highlighting; optional GPU or smaller local model to reduce CPU inference latency; user isolation only if multi-user deployment is adopted.

## 9. Known limitations

- Single-user loopback MVP: no authentication, conversation ownership, or per-user document ACLs; do not expose this service to untrusted networks.
- Synchronous OpenSearch retrieval runs in a worker thread; cancelling can stop the coroutine/stream path but cannot forcibly kill an already running Python thread.
- Qwen3-4B on CPU is slow (observed ~142 s to first token for 6 sources); `OLLAMA_TIMEOUT_SECONDS` must be sized accordingly.
- The index stores no section headings, so `section_name` is currently null even though the schema and UI support it.
- Browser interaction, PDF page navigation from citations, and responsive accessibility were not manually verified in this run.
