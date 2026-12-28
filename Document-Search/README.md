# Intelligent Document Search

A local, single-user document search application for finding passages in English-language documents. The document library supports PDF, DOCX, TXT, XLSX, CSV, MD/Markdown, JSON, HTML/HTM, PPTX, XML, and TSV. New search history entries deduplicate by normalized query, mode, format selection, and document creation-date range; rerunning an entry restores those filters. Older entries remain stored and are grouped by query/mode because their filter selections were not recorded. Search History and Recent Searches read the same grouped history API, so the same legacy query is not repeated in both places.

The worker validates uploads, extracts text, prepares previews, and indexes passages with source locations. The document library supports server-side filters for name, status, format, and creation-date range, with complete filtered PDF and Excel exports. The Search page uses hybrid retrieval; history deduplication is backed by PostgreSQL uniqueness and atomic upserts. See the [verification record](docs/PROGRESS.md) for phase status and remaining browser checks.

- [Project requirements](docs/PROJECT.md)
- [Architecture and API](docs/ARCHITECTURE.md)
- [Technology stack and prerequisites](docs/TECH_STACK.md)
- [Implementation phases](docs/PLAN.md)
- [Progress and verification](docs/PROGRESS.md)
- [Repository development standards](AGENTS.md)

The planned development environment is Windows x64 with PowerShell, Python 3.12 and uv, Node.js and npm, and Docker Desktop with WSL2. OpenSearch runs in Compose. PostgreSQL, FastAPI, and Vite run on the host. Embeddings use the local CPU model.

## Run locally

Use Node.js 22.12 or newer in the 22.x line and a running PostgreSQL instance. The original baseline is PostgreSQL 17. This workspace has PostgreSQL 19 installed and will verify against that instance using the existing application login.

For a new checkout, copy the environment template and set `DATABASE_URL` to the application connection string. URL-encode special characters in the password. FastAPI and Alembic use the repository-root `.env` regardless of working directory. An exported `DATABASE_URL` takes precedence. If you change `OPENSEARCH_PORT`, update `OPENSEARCH_URL` to match. [Pydantic Settings precedence](https://pydantic.dev/docs/validation/latest/concepts/pydantic_settings/)

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose config --quiet
docker compose up -d --wait
```

The OpenSearch node serves HTTP with its security plugin disabled and publishes its port on loopback for local development. If the container reports a low `vm.max_map_count`, check Docker Desktop's WSL2 settings. [OpenSearch Docker guide](https://docs.opensearch.org/latest/install-and-configure/install-opensearch/docker/)

Start the backend in a PowerShell terminal opened at the repository root.

```powershell
Set-Location backend
uv sync --locked
uv run alembic upgrade head
uv run alembic current
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Start the frontend in a second terminal opened at the repository root.

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open the [dashboard](http://127.0.0.1:5173/dashboard) to check local services and workspace totals. The navigation links use `/dashboard`, `/documents`, and `/search`; Vite serves the app on direct visits and refreshes. Desktop navigation can be collapsed, while smaller screens use a drawer. A production static server must also serve the app entry point for these routes. Vite proxies `/api` requests to FastAPI. The backend and frontend commands install from `backend/uv.lock` and `frontend/package-lock.json` respectively.

## Manage documents

- Select **Upload documents** to add one or more supported files. Supported formats are PDF, DOCX, TXT, XLSX, CSV, MD/Markdown, JSON, HTML/HTM, PPTX, XML, and TSV. The library shows extraction, chunking, embedding, and indexing while the worker runs. Ready means the preview is available and the chunks are visible in OpenSearch. Use **Retry** on a failed document. Image-only PDFs without a text layer fail with OCR disabled.
- Select **Import directory** and choose a local folder in the browser. Files in subfolders are included. Progress shows how many files were checked and which uploads were accepted, skipped, or failed. The library tracks processing separately. Cancelling or choosing an empty folder submits nothing.
- The folder-relative filename can appear beneath the document name. It is stored in PostgreSQL as metadata and is never used as a disk path. Stored originals receive generated filenames. Importing leaves the source files intact.
- `DOCUMENT_STORAGE_DIR` defaults to `data/documents` and must be dedicated to the application. `DOCUMENT_MAX_BYTES` defaults to 25 MiB per file. Relative paths resolve from the repository root. Back up PostgreSQL and managed storage together. Format validation is centralized in backend/frontend shared format lists (`backend/app/documents/formats.py`, `frontend/src/features/documents/api.ts`).
- Preview Ready PDFs inline or view extracted text for DOCX and TXT. **Download** returns the stored original. **Delete** hides the document immediately and schedules removal of its index entries, managed files, and metadata.
- The document library and search results load more items as you approach the end of the list. A **Load more** icon provides a keyboard-accessible fallback with a tooltip and accessible name. Failed page requests offer a retry; page requests stop after the last page. Queued and processing documents continue to receive status updates separately.

Run a single FastAPI instance with one worker. Processing state is durable in PostgreSQL and interrupted work is requeued on restart. The first ingestion may download the Docling layout models and the BGE embedding model. `OPENSEARCH_DOCUMENTS_INDEX` defaults to `document-search-chunks-v1`. Keep the same index name across restarts. The document API expects a loopback host. Browser requests with an Origin header must come from that same origin.

Stop FastAPI before running `uv run --locked alembic upgrade head` after an update. Revision `0003_requeue_for_indexing` queues documents that were already Ready so the new worker can index their existing originals.

### Configure chunking and reindex existing documents

Set `DOCUMENT_CHUNK_SIZE` and `DOCUMENT_CHUNK_OVERLAP` in the root `.env`, then restart FastAPI. Defaults are 384 content tokens and 48 overlapping tokens. Size can be 64–510, and overlap can be zero to half the chunk size. PDF and DOCX chunks preserve headings and source references. Overlap is applied within a section and page range. TXT preserves character offsets in its normalized preview text.

To apply changed settings to existing Ready documents, run from `backend/` with the worker running:

```powershell
uv run --locked python -m app.documents.reindex --all
# Or queue a single Ready document by ID.
uv run --locked python -m app.documents.reindex --document '<document-uuid>'
```

The command queues the existing originals, and the worker replaces each document's old chunks. The same command can rebuild the chunks in an empty index after restarting against that index.

### Search

The Search tab uses Hybrid search by default. Results are grouped by document, with passage previews and downloads. `POST /api/v1/search` accepts `query`, an optional `mode`, `page`, and `page_size`; API clients can still choose Keyword or Semantic mode. The response includes document scores, matching chunks, pagination, and elapsed milliseconds. `SEARCH_CANDIDATE_LIMIT` controls the per-mode candidate window, default 200 and maximum 1000. Totals and pages describe results within that window.

API clients using Keyword mode can wrap a phrase in double quotes to require the phrase. The Search page uses Hybrid, which can also return semantic matches that do not contain the phrase. `SEARCH_SEMANTIC_MIN_SCORE` defaults to 0.76 on the OpenSearch k-NN score scale and filters semantic candidates before fusion; keyword hits are retained independently. This initial setting was calibrated on a small local evaluation and may exclude relevant results or include irrelevant ones in other collections. Restart FastAPI after changing it. See the [live search verification](docs/SEARCH_VERIFICATION.md) for measured results and remaining limitations.

The backend loads the embedding model in the background at startup, reusing its pinned local snapshot when available. The Service status and Search pages show model loading or failure; the Search page becomes available when the models required for Hybrid search are ready. The API still supports Keyword search while the embedding model loads; Semantic and Hybrid return HTTP 503 until it is ready. Concurrent initialization is serialized. Search quality and browser verification remain under review; the verification record includes a manual browser checklist.

### Search history

Successful first-page searches are saved for the local application, including searches with no results. In the Search workspace, history appears beside search results; filters for query, UTC date range and sort are on the left. Rerun, delete or clear entries from the history panel. Previewing a passage replaces the history panel until **Back to history** is selected. On smaller screens the panels stack. Rerunning always searches the current index and records a new execution. Search responses remain available if history cannot be saved. For idempotent retries, API clients should send a unique `execution_id` UUID for each deliberate search and reuse it for retries; later result pages are not recorded. `GET /api/v1/search-history` supports `page`, `page_size`, `query`, `mode`, `start_date`, `end_date` and `sort`; dates use `YYYY-MM-DD` and UTC. `DELETE /api/v1/search-history/{id}` removes one entry and `DELETE /api/v1/search-history` clears all entries.

See the [Phase 5 verification checklist](docs/PHASE5_VERIFICATION.md) for the remaining browser and database-restart checks.

Optional cross-encoder reranking is disabled by default. To try it, set `SEARCH_RERANK_ENABLED=true` in `.env` and restart FastAPI. `SEARCH_RERANK_LIMIT` controls how many fused chunks are reordered, default 10 and maximum 100. The model may download on first use; it is initialized in the background and cached. Hybrid search returns HTTP 503 until both models are ready. Keyword and Semantic do not depend on reranker readiness. Reranked result order can differ from the displayed RRF scores. The [evaluation](docs/SEARCH_VERIFICATION.md) describes its CPU latency and limitations.

## Verify Phase 1

```powershell
curl.exe -fsS http://127.0.0.1:8000/api/v1/health/live
curl.exe -fsS http://127.0.0.1:5173/api/v1/health
```

Liveness returns HTTP 200 when FastAPI is running. Readiness returns HTTP 200 when PostgreSQL answers `SELECT 1` and OpenSearch reports a green or yellow cluster. An unavailable dependency produces HTTP 503 with both dependency flags. Confirm that the UI reports the same state and that `alembic current` reports the current repository head.

Run `uv run --locked ruff check .` and `uv run --locked python -m pytest -q` from `backend/`, and `npm run lint` and `npm run build` from `frontend/`. Stop the development servers with Ctrl+C. From the repository root, `docker compose down` stops OpenSearch and preserves its data volume.

### Verification status in this workspace

The latest Phase 3 review used the supplied PDF, DOCX, and TXT samples and ran 10 documents through an isolated PostgreSQL schema, file store, and OpenSearch index. It verified 8 indexed documents and 44 chunks before cleanup, with normalized 768-dimensional BGE embeddings throughout. A longer DOCX derived from the supplied corpus verified 23 actual same-section overlaps of 11 tokens. The review also verified direct BM25 and k-NN queries, reindexing existing documents, cleanup after a partial OpenSearch write and restart, and deletion across all three stores.

Readiness through Vite returned HTTP 200 during that review. See the [progress log](docs/PROGRESS.md) for the full review and subsequent database reset.

The browser folder import was verified in Edge with nested PDF and TXT files, cancellation, an empty directory, duplicates, oversized and empty files, and failed processing. A DOCX upload with folder-relative metadata also passed. The live database uses `0008_search_history`.

## Remaining MVP phases

4. Hybrid Search and Search UI
5. Search History Management
6. AI Chatbot Integration
7. Integration, Testing and Documentation

AI chat uses local Ollama/Qwen3 and existing hybrid retrieval; no paid AI API is required. See the [implementation plan](docs/PLAN.md) and [AI Chat verification record](docs/AI_CHAT_VERIFICATION.md).

## AI Chat

Open **AI Chat** from the application navigation. Conversations and messages persist in PostgreSQL. Chat retrieves current Ready-document passages through the existing Hybrid search service, streams local Ollama output over SSE, validates `[S#]` citations against the retrieved passages, and stores source snapshots with the assistant response. Search history is not written for internal RAG retrieval. The chat API supports conversation list/filter, create/read/rename/delete/clear, paged messages, send/stream, cancel, retry, regenerate, and source retrieval; see [architecture](docs/ARCHITECTURE.md#ai-chat-and-grounded-retrieval).

AI Chat requires `AI_CHAT_ENABLED=true`, a reachable `OLLAMA_BASE_URL`, and the configured `OLLAMA_MODEL` (default `qwen3:4b`) already available locally. The application does not download the generation model automatically. `/api/v1/chat/status` reports Ollama and model availability. If the model is unavailable, document management and keyword search remain available, while chat generation reports an error.

