# Architecture

One FastAPI application hosts the HTTP API and one ingestion worker. The React application has a document library, search and search history. Services bind to loopback for local development.

For explicitly selected chat documents, filename mentions are removed from the
retrieval and model question while the original user message is preserved. If a
broad spreadsheet question cannot be answered by the model with matched
evidence, chat may display up to six structured rows directly from retrieved
passages. For an all-documents search, each passage must additionally match the
question terms. The response identifies the source and warns that more rows may
exist; it does not infer totals or rankings from the displayed subset.

Audit Activity is an additive, single-user event log. PostgreSQL stores immutable
application-level snapshots without document foreign keys, so names and IDs
survive document deletion. Explicit search, document operations, processing
outcomes, and chat lifecycle events enqueue bounded, best-effort writes on a
separate worker; failures and queue overflow are logged. Search queries are
retained, but message contents, document contents, credentials, IP addresses,
and user identifiers are not. A browser-reported directory summary complements
individual uploads. Events are not a tamper-proof security audit and are not
backfilled. The `/api/v1/audit-logs` API supports database-filtered pagination,
date-scoped summaries, and streamed CSV export with spreadsheet formula
escaping; `/audit` presents these records. No audit deletion API is provided.

The frontend exposes `/dashboard`, `/documents`, `/search`, and `/chat` using browser history navigation. The dashboard reads the PostgreSQL-aggregated repository summary API and reuses the existing upload, preview, download and navigation flows. Search and history use tabs within a responsive workspace, with the selected tab stored in the URL query string. Search results can open a side-by-side document preview. The default search mode is selected by the application, and API clients retain their existing mode options. AI Chat reuses the same retrieval service and streams local Ollama generations; it stores conversations, messages, and citation snapshots in PostgreSQL. A static hosting server must fall back to the SPA entry point for frontend routes.

The document library offers a row-level scoped chat and bulk actions for selected Ready documents. Bulk deletion uses the existing per-document deletion API after confirmation. `POST /api/v1/documents/download-bundle` packages selected originals as a ZIP, validates that every original is available, handles duplicate filenames, and records a download event per document. Archive creation uses a spooled temporary file so larger bundles spill to disk. Individual actions remain available for other document statuses.

```mermaid
flowchart LR
    UI[React and MUI] --> API[FastAPI]
    API --> DB[(PostgreSQL)]
    API --> FS[(Managed local files)]
    API --> Worker[In-process ingestion worker]
    Worker --> DB
    Worker --> FS
    Worker --> Embed[Sentence Transformers]
    Worker --> OS[(OpenSearch)]
    API --> Embed
    API --> OS
```

PostgreSQL owns document IDs, metadata, file references, hashes, job state, and search history. Managed files hold originals and extracted preview text. The OpenSearch index is rebuildable from managed originals and document metadata. Changes to the embedding model or chunking rules require reindexing.

## Ingestion and deletion

1. Validate supported format and configured size limits using the centralized format registry. Use server-generated storage names. Stream uploads or import copies to temporary files and calculate a content hash. Enforce uniqueness in PostgreSQL and finalize the file before publishing the Queued record and job together. Clean up abandoned temporary files and reconcile unreferenced managed files after interruption.
2. The browser's folder picker enumerates selected files, including nested folders. Each supported file uses the normal upload route with an optional relative path. Validate relative paths as metadata and use generated IDs for all managed filesystem paths. The browser reports upload and processing outcomes.
3. Claim jobs transactionally. Parse PDF and PNG/JPEG images with Docling and local RapidOCR; Docling selects OCR regions while retaining native PDF text. DOCX and PPTX use the existing Docling pipeline. Parse TXT/MD/CSV/TSV/JSON/XML/HTML/XLSX with Python-native extractors. Record failure for unreadable, malformed, or textless input. Images are limited to 40 megapixels. Save preview text and chunk using the BGE tokenizer. Keep heading context and source locators within the 512-token budget, including special tokens. Assign deterministic chunk IDs within a document.
4. Replace the document's index entries on retry. Check individual bulk results and ensure index visibility before marking Ready. A failed job schedules durable cleanup when OpenSearch cannot remove its partial or stale chunks immediately. The worker retries that cleanup after restart. Interrupted jobs return to the queue, and an explicit retry reuses the existing document.
5. Mark deletion and enqueue cleanup in one database transaction. Check PostgreSQL readiness and deletion state before returning search results. Serialize processing and cleanup through the worker, and condition readiness updates on the document still being active. Clean up indexed chunks and managed files idempotently.

The document API exposes a nullable `processing_stage` alongside the existing status. The worker commits Extracting, Chunking, Embedding, and Indexing as it starts those operations. Chunking, embedding, and indexing can recur for each batch. Failed jobs retain their last stage, and Ready jobs clear it. Reindexing queues existing Ready rows and reuses the same pipeline and managed originals.

While a document is processing, nullable `indexed_chunks` and `total_chunks` fields report successfully indexed chunks. The worker makes a first chunking pass to determine the total, then reports each successful bulk batch. Extraction and the counting pass have no percentage; the percentage shown in the library measures chunk indexing only, not overall processing. Progress is cleared on completion, failure, retry, reindex, and recovery. Counting requires an extra chunking pass and can increase processing time.

Chunk size and overlap are configured in BGE tokens. Docling preserves headings and item references for PDF and DOCX, with page ranges where available. TXT locators are character offsets. Structured overlap stays within a section and page range, and the worker checks the model's full input limit before embedding.

## Search and history

Store searchable text, normalized 768-dimensional embeddings, document and chunk IDs, and locators in OpenSearch. Restrict BM25 and cosine k-NN candidate retrieval to document IDs that PostgreSQL marks Ready, then recheck status before returning results. The local implementation supports up to 65,536 Ready IDs per request. Filter semantic candidates by the configurable OpenSearch k-NN minimum score before fusion; the initial value is calibrated on the small local evaluation, not guaranteed for other corpora. Fuse by chunk ID in FastAPI with equal-weight RRF, using rank positions starting at one, a starting rank constant of 60, and chunk ID to break ties. Use a PDF page and text excerpt, or a DOCX/TXT location in extracted text, as the source locator. Use bounded candidate and context sizes.

Search `total` counts unique documents in the retrieved candidate set, not an exhaustive corpus match count. Responses additionally expose `results_scope`, `candidate_limit_reached` (at least one retrieval branch returned the configured chunk limit), and `has_next_page` within that candidate set. Hitting the limit does not prove that more relevant results exist; semantic retrieval may be approximate even when the limit is not hit. Pages rerun retrieval and are not a stable snapshot if the index changes between requests.

The backend initializes the pinned BGE model on a background thread and serializes model loading with a shared lock. It attempts a local-only load first; an uncached model can still be downloaded. `/api/v1/health` exposes `embedding_model` as `loading`, `ready`, or `failed`, while its overall dependency status continues to report PostgreSQL and OpenSearch. Keyword search remains available through the API during model initialization. Semantic and hybrid requests receive an actionable 503 until the model is ready; the Search page uses Hybrid and displays the loading state.

Optional hybrid reranking uses `cross-encoder/ms-marco-MiniLM-L6-v2` at revision `233902d25c440f23af6f7d6e94d2946bac0bee0a`. When enabled, a second background initializer loads the model using the local cache first. Its `rerank_model` health field reports `loading`, `ready`, `failed`, or `disabled`; keyword and semantic modes remain available while it initializes. The cross-encoder reorders a bounded prefix of fused chunks before grouping, keeping remaining chunks in their RRF order. Returned scores remain RRF scores; reranking affects order. No cross-encoder score cutoff is applied. Candidate limits and grouping can still affect document recall.

Search history stores query text, mode, selected formats, document creation-date bounds, result count, elapsed time, and latest search timestamp in PostgreSQL for the single-user application; it does not store passages or vectors. Search identity is the NFKC-normalized, case-folded, whitespace-collapsed query plus mode and canonical filters. A unique identity key and PostgreSQL/SQLite conflict-upsert ensure concurrent equivalent searches update one latest record. The additive migrations preserve all existing rows. Since legacy rows did not save filters, they are grouped for display by normalized query and mode only, and their occurrence count is retained; they are never merged with a new fully-filtered identity. New searches with complete metadata are deduplicated by the full identity and the API returns its latest record. Deleting a displayed legacy group removes its older rows only after the user confirms the grouped deletion. Successful first-page searches schedule an independent best-effort history write after the response. Requests may set `record_history` to false; automatic draft searches use this so only explicit searches enter history. Failed or invalid searches and pages after the first are not recorded. A history-write failure is logged without changing a successful search response. Rerunning an entry retrieves current results and restores the recorded mode and filters.

## AI Chat and grounded retrieval

Conversation document selections are stored as relational ID/name snapshots.
An empty selection means all Ready documents; a nonempty selection is validated
and intersected with Ready IDs before both keyword and vector retrieval. Deleted
or unavailable selections remain visible and block scoped requests until removed
or restored. Explicitly selected @mentions override the saved selection for one
message; the effective message scope is persisted so regeneration uses the same
IDs. Scoped prompts exclude earlier assistant answers, which may have used other
documents. On a completed response, the saved selection is cleared transactionally
if it has not changed since generation began; failed or cancelled responses
retain it. The message snapshots its scope so it remains visible and is reused
for regeneration. The filename-only policy-listing shortcut is disabled for scoped
requests. The library bulk selector and conversation context support up to 1,000
documents; a message supports up to 100 mentions. The selector searches Ready
document metadata using the existing paged document API.

The chat router is a thin HTTP boundary around the existing `execute_search` service and a reusable async Ollama provider. For a user turn, the backend persists the user message and a `generating` assistant row before streaming. It builds a bounded retrieval query from a short follow-up and recent user context, then runs Hybrid search with `record_history=false`. Only Ready-document chunk results are used. The backend deduplicates repeated document/chunk pairs, caps selected excerpts with `RAG_TOP_K` and `RAG_MAX_CONTEXT_CHARS`, and snapshots source identifiers, file names/formats, page where available, chunk ID, excerpt, and retrieval score in the assistant message.

The model receives the retrieved excerpts plus bounded recent conversation history; unverified assistant answers are excluded from that history. The prompt says conversation history resolves intent but is not factual evidence, treats document text as untrusted, and requires citations to retrieved `[S#]` values. Citation filtering occurs during accumulation. The response text is buffered until the evidence matcher checks it; progress events continue during generation. When some claims cannot be matched, the assistant keeps only claims that independently pass the matcher, shows them as one response, and notes the omissions. If no complete claim matches but retrieved text directly matches the question, it shows bounded verbatim excerpts from up to three unique documents; their displayed percentages measure the share of quoted characters, not model influence. Otherwise it returns an insufficient-evidence response. A successful response is emitted and saved as the same terminal content. This lexical heuristic can miss valid paraphrases and cannot prove entailment or factual correctness. Interrupted drafts are discarded. Earlier partially attributed or unattributed responses are preserved but collapsed behind a warning in the UI. Empty retrieval produces a clear insufficient-evidence answer without calling the model. Greetings and thanks are handled without document retrieval. There is no authentication in the single-user MVP; the API is loopback-only and has no per-user ownership boundary.

SSE events are `created`, `retrieval_started`, `retrieval`, `generation_started`, `delta`, `completed`, `cancelled`, and `failed`. A per-conversation async lock prevents concurrent message mutation, an application semaphore limits local model generations, and a client request UUID prevents duplicate user rows on retries. Cancel sets an event keyed by the assistant message ID; `await_or_stop` always cancels and awaits its pending operation before returning (including on outer task cancellation), generation cleanup closes the provider iterator defensively, and the semaphore/lock are released. Retry and regenerate create a new assistant version linked to the prior answer and reuse the original user turn rather than inserting another user message. Conversation history is paged; the UI loads the newest 100 messages and can prepend earlier pages without jumping the scroll position.

Known limits: follow-up retrieval uses a lightweight recent-user-question heuristic rather than a query-rewrite model call. Context is bounded by characters and message count rather than a tokenizer-based combined prompt budget. The current document index does not carry section headings, so source section metadata is null. If the embedding model is still loading or failed, chat waits briefly for readiness and otherwise falls back to keyword retrieval, reporting `retrieval_mode` in the SSE `retrieval` event. Local Qwen output can ignore a no-reasoning instruction; the provider filter discards unmarked leading text when it detects a reasoning-close marker, and the 2,048-token default completion budget leaves room for both analysis and the answer on CPU. Synchronous OpenSearch retrieval runs in a worker thread; cancelling the coroutine stops the request/stream path but cannot forcibly terminate an already running Python thread.

`tests/fixtures/rag_evaluation` contains a synthetic RAG evaluation corpus and manual observation procedure. `tests/rag_evaluation.py` scores recorded retrieval, scoped context, answer markers, and human-reviewed claim/citation support separately; missing measurements remain null. It does not create or access application data. Conversation message timestamps are made strictly increasing relative to prior messages within the existing process-local conversation lock to preserve retry and regeneration ordering when clock readings coincide.

## HTTP interface

All routes use the `/api/v1` prefix. JSON responses use typed schemas and consistent error codes and messages. Preview and download endpoints return file or text responses.

| Method and route | Behavior |
|---|---|
| `GET /health` | Report application and dependency readiness. |
| `GET /dashboard/summary?days=7|30` | Return PostgreSQL-aggregated repository totals, UTC upload activity, file-type counts/storage, inferred folder count from saved relative paths, processing/failure counts, and bounded recent/largest document lists. No activity event log or storage quota is implied. |
| `POST /documents`, `GET /documents` | Accept a multipart upload with optional `relative_path` and return its ID and status, or list documents with processing state. |
| `GET /documents/paged` | Return a bounded document page with total count and whether more items remain. Optional `search` matches name or relative path, and repeated `status` and `formats` values narrow the page. The existing unpaged list remains available. |
| `GET /documents/{id}` | Return document metadata and processing status. |
| `GET /documents/{id}/preview`, `GET /documents/{id}/download` | Serve inline PDF or plain extracted text for preview, and the original for download. |
| `DELETE /documents/{id}`, `POST /documents/{id}/retry` | Request deletion or requeue a failed document. |
| `POST /search` | Accept query, mode, page, page size, optional formats and UTC document-creation dates. Return ranked documents and matching chunks, scores, locators, elapsed time, and the bounded candidate limit. Filters restrict retrieval to ready documents before ranking. |
| `GET /search-history` | List unique latest search identities with query/mode/history-time filters and newest/oldest ordering. Responses include saved formats and document creation-date filters. History-time filters use UTC. |
| `DELETE /search-history/{id}`, `DELETE /search-history` | Delete one entry or clear application history. |
| `GET /chat/status` | Report AI chat enablement, Ollama availability, and configured model availability. |
| `POST /chat/conversations`, `GET /chat/conversations` | Create a conversation or list/filter/paginate conversations by title and recent activity. |
| `GET /chat/conversations/{id}`, `PATCH /chat/conversations/{id}`, `DELETE /chat/conversations/{id}`, `DELETE /chat/conversations` | Read recent conversation messages, rename, delete one, or clear all. Deletes reject while generation is active. |
| `GET /chat/conversations/{id}/messages` | Page messages in chronological order, including source snapshots. |
| `GET /chat/conversations/{id}/documents`, `PUT /chat/conversations/{id}/documents` | Read or replace the persisted document selection. Missing document snapshots remain visible until removed. |
| `POST /chat/conversations/{id}/messages` | Persist a user turn and stream a grounded response using SSE; accepts an idempotency request UUID. |
| `POST /chat/messages/{id}/cancel`, `/retry`, `/regenerate`, `GET /chat/messages/{id}/sources` | Stop active generation, create a retry/regenerated assistant version, or retrieve persisted source metadata. |
