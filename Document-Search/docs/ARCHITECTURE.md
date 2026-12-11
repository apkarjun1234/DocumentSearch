# Architecture

One FastAPI application hosts the HTTP API and one ingestion worker. The React application has a document library, search and search history. Services bind to loopback for local development.

The frontend exposes `/dashboard`, `/documents`, and `/search` using browser history navigation. The dashboard reads existing health, document-count and search-history APIs. Search and history use tabs within a responsive workspace, with the selected tab stored in the URL query string. Search results can open a side-by-side document preview. The default search mode is selected by the application, and API clients retain their existing mode options. A static hosting server must fall back to the SPA entry point for frontend routes.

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
3. Claim jobs transactionally. Parse PDF, DOCX, PPTX, and supported Docling HTML/XLSX inputs with Docling and OCR disabled. Parse TXT/MD/CSV/TSV/JSON/XML/HTML with Python-native extractors (UTF-8, structured row/key/path flattening, and HTML script/style stripping). Record failure for unreadable, malformed, or textless input. Save preview text and chunk using the BGE tokenizer. Keep heading context and source locators within the 512-token budget, including special tokens. Assign deterministic chunk IDs within a document.
4. Replace the document's index entries on retry. Check individual bulk results and ensure index visibility before marking Ready. A failed job schedules durable cleanup when OpenSearch cannot remove its partial or stale chunks immediately. The worker retries that cleanup after restart. Interrupted jobs return to the queue, and an explicit retry reuses the existing document.
5. Mark deletion and enqueue cleanup in one database transaction. Check PostgreSQL readiness and deletion state before returning search results. Serialize processing and cleanup through the worker, and condition readiness updates on the document still being active. Clean up indexed chunks and managed files idempotently.

The document API exposes a nullable `processing_stage` alongside the existing status. The worker commits Extracting, Chunking, Embedding, and Indexing as it starts those operations. Chunking, embedding, and indexing can recur for each batch. Failed jobs retain their last stage, and Ready jobs clear it. Reindexing queues existing Ready rows and reuses the same pipeline and managed originals.

Chunk size and overlap are configured in BGE tokens. Docling preserves headings and item references for PDF and DOCX, with page ranges where available. TXT locators are character offsets. Structured overlap stays within a section and page range, and the worker checks the model's full input limit before embedding.

## Search and history

Store searchable text, normalized 768-dimensional embeddings, document and chunk IDs, and locators in OpenSearch. Restrict BM25 and cosine k-NN candidate retrieval to document IDs that PostgreSQL marks Ready, then recheck status before returning results. The local implementation supports up to 65,536 Ready IDs per request. Filter semantic candidates by the configurable OpenSearch k-NN minimum score before fusion; the initial value is calibrated on the small local evaluation, not guaranteed for other corpora. Fuse by chunk ID in FastAPI with equal-weight RRF, using rank positions starting at one, a starting rank constant of 60, and chunk ID to break ties. Use a PDF page and text excerpt, or a DOCX/TXT location in extracted text, as the source locator. Use bounded candidate and context sizes.

The backend initializes the pinned BGE model on a background thread and serializes model loading with a shared lock. It attempts a local-only load first; an uncached model can still be downloaded. `/api/v1/health` exposes `embedding_model` as `loading`, `ready`, or `failed`, while its overall dependency status continues to report PostgreSQL and OpenSearch. Keyword search remains available through the API during model initialization. Semantic and hybrid requests receive an actionable 503 until the model is ready; the Search page uses Hybrid and displays the loading state.

Optional hybrid reranking uses `cross-encoder/ms-marco-MiniLM-L6-v2` at revision `233902d25c440f23af6f7d6e94d2946bac0bee0a`. When enabled, a second background initializer loads the model using the local cache first. Its `rerank_model` health field reports `loading`, `ready`, `failed`, or `disabled`; keyword and semantic modes remain available while it initializes. The cross-encoder reorders a bounded prefix of fused chunks before grouping, keeping remaining chunks in their RRF order. Returned scores remain RRF scores; reranking affects order. No cross-encoder score cutoff is applied. Candidate limits and grouping can still affect document recall.

Search history stores query text, mode, result count, elapsed time, and timestamp in PostgreSQL for the single-user application; it does not store passages or vectors. Successful first-page searches schedule an independent best-effort history write after the response. Requests may set `record_history` to false; the frontend uses this for automatic draft searches so only explicit searches enter history. The frontend assigns a new `execution_id` to each intentional search and reuses it for a retry and later pages. Its unique history ID deduplicates first-page retries; clients that omit the optional ID cannot deduplicate a retried request. Failed or invalid searches and pages after the first are not recorded. A history-write failure is logged without changing a successful search response. Rerunning an entry creates a new execution and uses the current index.

## HTTP interface

All routes use the `/api/v1` prefix. JSON responses use typed schemas and consistent error codes and messages. Preview and download endpoints return file or text responses.

| Method and route | Behavior |
|---|---|
| `GET /health` | Report application and dependency readiness. |
| `POST /documents`, `GET /documents` | Accept a multipart upload with optional `relative_path` and return its ID and status, or list documents with processing state. |
| `GET /documents/paged` | Return a bounded document page with total count and whether more items remain. Optional `search` matches name or relative path, and repeated `status` and `formats` values narrow the page. The existing unpaged list remains available. |
| `GET /documents/{id}` | Return document metadata and processing status. |
| `GET /documents/{id}/preview`, `GET /documents/{id}/download` | Serve inline PDF or plain extracted text for preview, and the original for download. |
| `DELETE /documents/{id}`, `POST /documents/{id}/retry` | Request deletion or requeue a failed document. |
| `POST /search` | Accept query, mode, page, page size, optional `document_ids`, and optional `formats`. Return ranked documents and matching chunks, scores, locators, elapsed time, and the bounded candidate limit. Filters restrict retrieval to ready documents before ranking. |
| `GET /search-history` | List history with pagination, query/mode/date filters and newest/oldest ordering. Date filters use UTC. |
| `DELETE /search-history/{id}`, `DELETE /search-history` | Delete one entry or clear application history. |
