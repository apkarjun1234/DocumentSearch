# DocuVault — Comprehensive Project Audit Report

Date: 2026-12-28 · Mode: **Read-only audit** (no repository files modified).  
Scope: `backend/app/`, `backend/alembic/`, `frontend/src/`, `compose.yaml`, `backend/pyproject.toml`, `frontend/package.json`, `.gitignore`, and project root.

---

## 1. Overall Assessment

DocuVault is a **well-structured, functional single-user local MVP** with solid engineering discipline in core areas:
- Clean feature separation (`documents`, `search`, `history`, `dashboard`, `chat`).
- Durable PostgreSQL-backed ingestion queue with `SKIP LOCKED`, restart recovery, deterministic chunk IDs, and OpenSearch mapping verification.
- Strong security fundamentals for a local app (parameterized SQLAlchemy queries, loopback/Origin CSRF guard via `DocumentRoute`, `X-Content-Type-Options: nosniff`, zip-slip/zip-bomb checks, UTF-8/null-byte validation, SHA-256 deduplication, prompt-injection framing, and `[S#]` citation filtering).
- Clean frontend React 19 + strict TypeScript + MUI 7 foundation with working ESLint, `tsc --noEmit`, Vite build, and 78 passing backend `pytest` checks.

**Key weak spots preventing production readiness:**
1. **RAG quality bottleneck**: Chat feeds ~360-character search UI snippets into the LLM instead of full indexed chunks, cutting policy clauses mid-sentence.
2. **Reliability bugs**: Unhandled `date.max` overflow (`500`), no startup recovery for orphaned `generating` chat messages, transient HTTP `500` hiding the entire frontend app, and silent `204` on deleting missing documents.
3. **Scalability & latency**: Unbounded memory loads in exports/search/chat history, full-table window scan on `search_history`, missing indexes on `documents.created_at` and FK lookup columns, and an `870 kB` single frontend bundle.
4. **Security & operational gaps**: Dashboard router skips `DocumentRoute`, OpenSearch runs without security plugin (loopback-only), XML validation uses brittle substring matching, no authentication/RBAC (by MVP design), and zero frontend automated tests.

---

## 2. Prioritized Findings

### Summary by Priority

| Priority | Count | Key Themes |
| --- | ---: | --- |
| **Critical** | 1 | RAG answers rely on truncated ~360-char snippets instead of full chunk text |
| **High** | 7 | `date.max` 500 crashes, missing `DocumentRoute` on dashboard, orphaned `generating` chat rows, `BackendAvailability` hiding entire UI on any 500, silent truncation of >300K-char indexed docs, unbounded search/chat DB loads, no auth boundary (if ever exposed beyond loopback) |
| **Medium** | 12 | Missing DB indexes, `search_history` full-table window scan, unescaped `ILIKE` in chat search, double parsing on upload, redundant OpenSearch round-trips, N-request document polling, dropped overlapping searches & hardcoded `'hybrid'` auto-search mode, zero frontend tests, unsplit `870 kB` JS bundle, `codex-session-*.md` (7.7 MB) in repo root, un-bounded PDF/Excel exports, missing backend type-checker & narrow Ruff rules |
| **Low** | 9 | UI typos (`Loading preview?`, `Checking?`), raw download anchor error handling, `DocumentLibrary` `calc(100% - 32px)` & commented JSX, duplicated `sameValues` & format lists, `date.today()` local TZ in exports, `largest_documents` slicing mismatch, `SearchHistory` deleting resets to page 1, Dashboard missing `/chat` quick action & route titles, `section_name` always `null` |

---

### Critical

#### C-1 · RAG feeds truncated ~360-character UI snippets to the LLM
- **Where**: `backend/app/search/routes.py` (`snippet()`, `execute_search()`) and `backend/app/chat/routes.py` (`_source_context()`).
- **Explanation**: `execute_search()` calls `snippet(source["text"], payload.query)`, which slices every chunk down to `~360` chars. `_source_context()` then takes `chunk.snippet[:min(3000, budget)]`, thinking it may receive up to 3,000 chars — even though `RAG_MAX_CONTEXT_CHARS` is `8000`.
- **Impact**: Real document chunks (~384 tokens / ~1,500 chars) are cut off mid-sentence (observed in screenshots: `Casual & Sick Leave (CSL): 1...`), causing incomplete answers, missed caveats, or hallucinations on policy/contract documents.
- **Recommended solution**: Add an internal retrieval helper (e.g., `retrieve_chunks_for_rag()` or an internal `include_full_text: bool = False` option on `execute_search`) so Search UI keeps crisp 360-char highlighted snippets while RAG passes full chunk text up to `rag_max_context_chars`.

---

### High

#### H-1 · `to_date = 9999-12-31` (`date.max`) triggers HTTP 500 `OverflowError`
- **Where**: `backend/app/documents/routes.py` (`document_conditions`, line ~90) and `backend/app/search/routes.py` (`document_date_conditions`, line ~169).
- **Explanation**: Both compute `to_date + timedelta(days=1)` without guarding `to_date < date.max`. By contrast, `backend/app/search/history.py` already guards `end_date < date.max`.
- **Impact**: Unhandled `OverflowError` returns HTTP 500 on document listing, exports, and search. Combined with H-4, this blanks out the entire frontend UI.
- **Recommended solution**: Guard `if to_date and to_date < date.max:` (matching `search/history.py`), and extract one shared UTC date-range helper.

#### H-2 · Dashboard router bypasses `DocumentRoute` (missing Host/Origin guard)
- **Where**: `backend/app/dashboard/routes.py` (line 12).
- **Explanation**: `documents`, `search`, `history`, and `chat` routers all set `route_class=DocumentRoute` (enforcing loopback `Host` and same-origin `Origin`). `dashboard/routes.py` omits it.
- **Impact**: Inconsistent CSRF/DNS-rebinding boundary on `/api/v1/dashboard/summary` (leaks document names, sizes, counts, and upload history to cross-origin sites if visited locally).
- **Recommended solution**: Add `route_class=DocumentRoute` to `dashboard.router`.

#### H-3 · No startup recovery for `chat_messages` stuck in `generating`
- **Where**: `backend/app/main.py` (`lifespan`) and `backend/app/chat/routes.py`.
- **Explanation**: `processing.recover()` resets documents stuck in `processing` back to `queued` on startup, but `chat_messages` has no equivalent cleanup for rows left in `status='generating'` after a crash, kill, or power loss.
- **Impact**: Messages remain permanently stuck as `generating` in PostgreSQL and show infinite spinners when reopened.
- **Recommended solution**: On FastAPI startup, mark any `chat_messages` where `status IN ('pending', 'generating')` as `failed` with `error_message="Generation was interrupted by a server restart."`.

#### H-4 · Any single HTTP `500` hides the entire application UI
- **Where**: `frontend/src/services/apiFetch.ts` (line 6) and `frontend/src/components/BackendAvailability.tsx` (line 30).
- **Explanation**: `apiFetch` dispatches `BACKEND_UNAVAILABLE_EVENT` on `[500, 502, 504]`, and `BackendAvailability` responds by setting `display: none` on the whole app (destroying scroll/form perception, hiding snackbar errors, and blocking navigation to healthy pages).
- **Impact**: One isolated bug in an export or search query makes the entire app appear completely down.
- **Recommended solution**: Only trigger the full-screen outage overlay on network errors / `502` / `504` (or failed `/health/live` probe). Let `500` errors surface inline via the caller's error banner/snackbar.

#### H-5 · Non-Docling files silently drop all searchable content past 300,000 characters
- **Where**: `backend/app/documents/extraction.py` (`MAX_PREVIEW_CHARS = 300_000`, `_limit()`).
- **Explanation**: `extract_structured_text()` applies `_limit()` to the extracted text used for **both** preview **and** OpenSearch indexing (`processing.py` calls `chunks_for(text, ...)` on that truncated string).
- **Impact**: Large TXT, MD, CSV, TSV, XLSX, HTML, JSON, or XML files silently lose everything after 300K chars with no warning in document status, search, or AI Chat.
- **Recommended solution**: Decouple preview truncation (cap when writing `.preview.txt`) from indexing text, and record a truncation warning/metadata field if a document exceeds any hard safety cap.

#### H-6 · Unbounded database loads in chat retry/regenerate & exports
- **Where**:
  - `backend/app/chat/routes.py` (`regeneration_target()` loads *all* conversation messages into Python just to verify the target is last; `start_generation()` retry/regenerate branch loads *all* prior completed messages with no `.limit()`).
  - `backend/app/documents/routes.py` (`get_export_documents()` loads every matching `Document` row into memory and builds the entire PDF/XLSX in `BytesIO`).
  - `backend/app/documents/routes.py` (`GET /api/v1/documents` unpaged legacy endpoint returns every row).
- **Impact**: Memory spikes and hitting PostgreSQL's `statement_timeout=3000` (3 s) as libraries or long conversations grow.
- **Recommended solution**: Replace `regeneration_target` scan with two indexed `LIMIT 1` queries; add `.order_by(...desc()).limit(settings.chat_history_max_messages)` on the retry/regenerate history query; add a clear row cap (e.g. `10,000`) or streaming export guard; deprecate/cap unpaged `GET /documents`.

#### H-7 · No authentication / authorization & OpenSearch security disabled (scope-gated)
- **Where**: `compose.yaml` (`DISABLE_SECURITY_PLUGIN: "true"`), `backend/app/main.py`, all routers.
- **Explanation**: Intentional for the single-user loopback MVP (`docs/PROJECT.md`). However, there is no auth, RBAC, per-user document ownership, conversation ownership, or rate limiting.
- **Impact**: Safe *only* while strictly bound to `127.0.0.1` on a single-user workstation; unsafe to expose on LAN or production.
- **Recommended solution**: Keep loopback bindings documented prominently; before any multi-user/network deployment, add authentication, OpenSearch security/TLS, reverse-proxy rate limiting, and row-level ownership checks.

---

### Medium

#### M-1 · Missing database indexes on hot filter/sort/FK columns
- **Where**: `backend/app/documents/model.py`, `backend/app/chat/model.py`, `backend/alembic/versions/`.
- **Explanation**: `documents.created_at` (used in `ORDER BY created_at DESC, id`, dashboard date aggregations, and search date filtering) and `documents.format` have no indexes. `chat_messages.parent_message_id` and `chat_message_sources.document_id` are unindexed.
- **Impact**: Sequential scans and slower pagination/dashboard summaries as table sizes grow.
- **Recommended solution**: Add an additive Alembic migration creating `(status, created_at, id)` and `(format, status)` indexes on `documents`, plus `chat_messages(parent_message_id)` and `chat_message_sources(document_id)`.

#### M-2 · `search_history` list runs window function across entire table before filtering
- **Where**: `backend/app/search/history.py` (`list_history()`).
- **Explanation**: The `latest` subquery computes `ROW_NUMBER()` and `COUNT()` partitioned by `identity_key` across *every* row in `search_history` before applying `query`, `mode`, or date filters in the outer query.
- **Impact**: Query time grows linearly with total history size and can trigger the 3 s `statement_timeout`.
- **Recommended solution**: Push matching filter predicates (`mode`, date bounds) into the inner subquery where semantically safe, or maintain a dedicated latest-summary projection if history grows past tens of thousands of rows.

#### M-3 · Unescaped SQL `ILIKE` wildcards in chat conversation search
- **Where**: `backend/app/chat/routes.py` (`list_conversations()`, line ~251).
- **Explanation**: Uses `ChatConversation.title.ilike(f"%{query.strip()}%")` without escaping `\`, `%`, or `_` (unlike `documents/routes.py` and `search/history.py`, which escape properly).
- **Impact**: Searching `_` or `%` matches unrelated conversations (minor functional/UX bug and consistency gap).
- **Recommended solution**: Reuse `contains_pattern()` from a shared persistence helper.

#### M-4 · Search architecture sends up to 65,536 document IDs & groups in Python
- **Where**: `backend/app/search/routes.py` (`execute_search()`).
- **Explanation**: Every search executes (1) a SQL query loading all matching Ready UUIDs, (2) an extra `client.indices.exists()` round-trip, (3) a `terms` filter with all Ready UUIDs (hard-capped at 65,536), and (4) Python-side grouping and pagination after fetching up to `200` hits per mode.
- **Impact**: Extra latency on every query, high payload overhead with thousands of documents, and a hard ceiling at 65,536 documents.
- **Recommended solution**: Remove the per-request `indices.exists()` call (catch `NotFoundError` — already handled right below it!). Longer term, consider syncing `status`, `format`, and `created_at` metadata into OpenSearch so filtering happens inside OpenSearch with no huge `terms` list.

#### M-5 · Redundant double parsing on upload & zip-bomb header trust
- **Where**: `backend/app/documents/storage.py` (`_validate_text()`, `_validate_zip()`) and `backend/app/documents/extraction.py` (`extract_xml()`).
- **Explanation**:
  - `stage()` parses entire JSON/XML/CSV/TSV files synchronously on the HTTP upload request thread, and the background worker parses them again.
  - `_validate_zip()` sums `entry.file_size` from the untrusted ZIP central directory header rather than enforcing actual decompressed byte counts during read.
  - `extract_xml()` rejects any file containing the literal substring `"<!DOCTYPE"` or `"<!ENTITY"`, blocking legitimate XML/docs discussing DTDs, while using stdlib `ElementTree` instead of `defusedxml`.
- **Impact**: Slower uploads and extra RAM spikes on large files; theoretical zip-bomb bypass via spoofed headers; false-positive rejections on technical XML docs.
- **Recommended solution**: Keep lightweight upload validation in `stage()` (or enforce actual streaming byte limits when reading zip entries), consider `defusedxml` (pure Python, MIT-compatible) for XML parsing, and validate DTDs properly instead of raw substring search.

#### M-6 · Redundant OpenSearch round-trips & chatty stage DB updates during indexing
- **Where**: `backend/app/documents/index.py` (`remove()`, `replace()`).
- **Explanation**: `remove()` re-fetches and validates the full OpenSearch index mapping and issues `refresh()` on every single call. `replace()` writes 3 separate PostgreSQL `UPDATE` transactions per 16-chunk batch (`chunking`, `embedding`, `indexing`).
- **Impact**: Unnecessary OpenSearch/PostgreSQL chatter when indexing large documents or bulk-deleting.
- **Recommended solution**: Validate index mapping once on startup/first use (with a periodic/error re-check), and only emit `on_stage` DB updates when the stage *actually changes*.

#### M-7 · `DocumentLibrary` polls N individual HTTP requests every 1.5 s
- **Where**: `frontend/src/features/documents/DocumentLibrary.tsx` (lines ~213–228).
- **Explanation**: Runs `Promise.all(activeIds.map(id => request('/api/v1/documents/' + id)))` every 1.5 s.
- **Impact**: Uploading a folder of 20 files triggers 20 simultaneous HTTP requests every 1.5 s (13+ req/s) competing with the worker on SQLite/PostgreSQL.
- **Recommended solution**: Refresh the current page with one `GET /api/v1/documents/paged` request (or add a lightweight `ids=` query param) every 2 s.

#### M-8 · `SearchPage` drops overlapping searches & hardcodes `'hybrid'` on auto-search
- **Where**: `frontend/src/features/search/SearchPage.tsx` (`run()` line ~99, `startAutoSearch()` line ~161, `loadMore()` line ~207).
- **Explanation**:
  - `if (requestInFlight.current) return` silently discards rapid clicks/pagination requests instead of aborting the stale request with `AbortController`.
  - `startAutoSearch` hardcodes `'hybrid'`, ignoring `initialSearch.mode` if a user opened a `keyword` or `semantic` search from History and adjusted a filter.
  - `useInfiniteScroll` calls `run(submitted, response.page + 1)` without explicitly passing `recordHistory = false`.
- **Impact**: Dropped user actions, inconsistent search mode when tweaking a rerun search, and confusing code intent.
- **Recommended solution**: Track an `AbortController` ref per request (aborting older page-1 searches), preserve the active mode in state, and pass `false` explicitly on pagination calls.

#### M-9 · `save_document` moves staged file inside the DB transaction before commit
- **Where**: `backend/app/documents/routes.py` (`save_document()`, line ~184).
- **Explanation**: `staged.replace(...)` runs inside `with session.begin():` before the transaction commits.
- **Impact**: If `commit()` fails (timeout, constraint, connection drop), the file is orphaned on disk until the next restart cleanup.
- **Recommended solution**: Commit first? Wait — if commit succeeds and `replace()` fails, DB points to a missing file (even worse unless handled!). Best practical approach: keep `replace()` before commit, and in an `except` block delete the moved target path only if the DB transaction rolled back (`target.unlink(missing_ok=True)`), or rely on startup cleanup plus explicit rollback cleanup.

#### M-10 · Zero frontend automated tests & limited Python static checks
- **Where**: `frontend/package.json` (no Vitest/RTL/Playwright); `backend/pyproject.toml` (`select = ["E", "F", "I"]`, no `mypy`/`pyright`).
- **Explanation**: All 78 automated tests are backend-only. Frontend regressions (SSE parsing, chat source visibility rules, filters, upload queue, focus states) rely entirely on manual testing. Ruff omits bugbear (`B`), security (`S`), pyupgrade (`UP`), and async (`ASYNC`) rules.
- **Impact**: UI regressions slip through builds undetected (as seen with the `Loading preview?` / `Checking?` typos, composer double-border, and dark-on-dark user bubble).
- **Recommended solution**: Add Vitest + React Testing Library for critical pure helpers (`parseSseBlock`, `selectionFromFile`, `documentPageUrl`) and chat/search components; gradually enable Ruff `B`, `UP`, `SIM` rules.

#### M-11 · Unsplit `870 kB` frontend bundle (missing route lazy-loading)
- **Where**: `frontend/src/App.tsx`.
- **Explanation**: Dashboard, Documents, Search, and AI Chat (including `react-markdown`, `remark-gfm`, and `CodeBlock`) are all eagerly imported into one chunk (`870.82 kB` minified / `265 kB` gzip).
- **Impact**: Slower initial parse/load on every route (e.g., visiting Dashboard loads Markdown parsing code).
- **Recommended solution**: Use `React.lazy()` + `<Suspense>` per top-level route in `App.tsx` (instant clean split below Vite's 500 kB threshold).

#### M-12 · Large session transcript (7.7 MB) left in repository root
- **Where**: `C:\Workspace\Document-Search\codex-session-01a25ab5-a9d3-7670-af7f-73185359db49.md` (`7,717,710` bytes), not listed in `.gitignore`.
- **Explanation**: Huge raw conversation dump sits at repo root and is easy to accidentally commit or search across.
- **Impact**: Bloats git history/clones and slows ripgrep/IDE indexing; may inadvertently contain local paths or logs.
- **Recommended solution**: Remove it or move it out of the repo (or add to `.gitignore`).

---

### Low

#### L-1 · User-facing typos: `Loading preview?` and `Checking?`
- **Where**: `frontend/src/components/DocumentPreviewDialog.tsx` (line 55) and `frontend/src/components/BackendAvailability.tsx` (line 38).
- **Impact**: Question mark rendered instead of ellipsis (`…`) during loading states — looks unpolished.
- **Recommended solution**: Replace `?` with `…`.

#### L-2 · Raw `<a href="/api/v1/documents/.../download">` links skip error feedback
- **Where**: `frontend/src/features/documents/DocumentLibrary.tsx` and `frontend/src/features/health/ServiceStatus.tsx` and `frontend/src/features/search/SearchWorkspace.tsx`.
- **Impact**: If a file is missing on disk (`404`) or deleted concurrently, the browser navigates away to a raw JSON error payload instead of staying in the app with a snackbar error.
- **Recommended solution**: Keep direct links for small simplicity or use a small `downloadDocument()` fetch/blob helper with error toast for consistent UX (matching `exportDocuments`).

#### L-3 · Layout hack & dead commented JSX in `DocumentLibrary.tsx`
- **Where**: `frontend/src/features/documents/DocumentLibrary.tsx` (line 253: `width: 'calc(100% - 32px)', boxSizing: 'content-box'`; commented-out Format column lines `329`, `353`; commented-out Chip in `SearchPage.tsx` line `312`).
- **Impact**: Fragile spacing and dead code clutter.
- **Recommended solution**: Remove commented-out JSX and use standard `boxSizing: 'border-box'` with `p: 2` (matching Dashboard and Search).

#### L-4 · Duplicated helpers and hardcoded format lists
- **Where**:
  - `sameValues()` duplicated in `DocumentLibrary.tsx` and `SearchPage.tsx`.
  - `SUPPORTED_EXTENSIONS` / `DOCUMENT_FORMAT_OPTIONS` duplicated in `frontend/src/features/documents/api.ts`, mirroring `backend/app/documents/formats.py`.
  - `contains_pattern()` exists in `documents/routes.py` and is re-implemented inline in `search/history.py` (and missing in `chat/routes.py`).
  - `date.today()` used in `documents/routes.py` exports instead of `datetime.now(UTC).date()` (inconsistent with rest of app).
- **Impact**: Drift risk when adding a new document format or changing timezone rules.
- **Recommended solution**: Extract tiny shared helpers (`sameValues` in frontend `src/utils/`, `contains_pattern` and `date_bounds` in backend shared module); optionally expose supported formats from `/api/v1/health` or a metadata endpoint if formats change frequently.

#### L-5 · `SearchHistory.tsx` resets to page 1 on every delete
- **Where**: `frontend/src/features/history/SearchHistory.tsx` (line 141).
- **Impact**: Deleting one item on page 3 jumps the user back to page 1.
- **Recommended solution**: Only step back one page if the deleted item was the last row on the current page.

#### L-6 · Dashboard gaps: missing `/chat` quick action & unused API rows
- **Where**: `frontend/src/features/health/ServiceStatus.tsx`.
- **Explanation**: `DashboardRoute` only supports `/documents` and `/search` (omits `/chat`). The backend sends 5 `largest_documents`, while the UI calls `.slice(0, 3)`. Also `SearchWorkspace.tsx` uses `createPortal` for history filters, adding mild unnecessary complexity.
- **Impact**: Minor discoverability and consistency gaps.
- **Recommended solution**: Add an **AI Chat** quick action card, display all 5 largest documents (or cap SQL query to 3), and optionally render `SearchHistory` filters inline.

#### L-7 · Document deletion does not handle stale `chat_message_sources` citations
- **Where**: `backend/app/documents/routes.py` (`delete`) and `backend/app/chat/model.py` (`ChatMessageSource.document_id` has no FK).
- **Impact**: Good that chat history isn't wiped when a doc is deleted, **but** clicking a source chip from a deleted doc opens `DocumentPreviewDialog` with `"Unable to load this preview."` instead of `"This document was deleted"`.
- **Recommended solution**: Return/mark `document_exists` when reading chat messages/sources (or handle `404` specifically in `DocumentPreviewDialog` with clear copy).

#### L-8 · Missing `document.title` updates per route & `section_name` always `null`
- **Where**: `frontend/src/App.tsx`; `backend/app/documents/index.py` & `backend/app/chat/routes.py`.
- **Impact**: Browser tabs always say the same static title; `section_name` column/UI exists in DB & schema but is never populated from Docling headings.
- **Recommended solution**: Set `document.title` in `App.tsx` on route change. Populate `heading` / `section_name` in OpenSearch mapping on the next planned index rebuild.

#### L-9 · Minor polish: `DocumentUploadDialog` & `CodeBlock`
- **Where**: `frontend/src/features/documents/DocumentUploadDialog.tsx` (no abort/cancel button during sequential multi-file uploads); `frontend/src/features/chat/CodeBlock.tsx` (zero-dep highlighter covers common languages, not niche ones like Rust/Go/Java/C#).
- **Impact**: Minor UX limitations for power users.
- **Recommended solution**: Keep zero-dep `CodeBlock` unless users need broader highlighting; add an `AbortController` cancel button to `DocumentUploadDialog` when uploading large folders.

---

## 3. Recommended Implementation Roadmap

### Phase 1 — Quick Bug & Reliability Wins (Low risk, high impact)
1. Fix **`C-1`**: Pass full indexed chunk text (bounded by `rag_max_context_chars`) to RAG instead of ~360-char snippets.
2. Fix **`H-1`**: Guard `to_date < date.max` in `documents/routes.py` and `search/routes.py` using one shared helper.
3. Fix **`H-2`**: Add `route_class=DocumentRoute` to `dashboard/routes.py`.
4. Fix **`H-3`**: Add startup recovery for `chat_messages` stuck in `pending` / `generating`.
5. Fix **`H-4`**: Stop `apiFetch`/`BackendAvailability` from hiding the whole app on HTTP `500`.
6. Fix **`L-1`**, **`M-3`**: Fix `Loading preview?` / `Checking?` typos and escape `ILIKE` wildcards in `chat/routes.py`.
7. Remove/ignore the 7.7 MB `codex-session-*.md` root file (**`M-12`**).

### Phase 2 — Performance, DB & Scalability
1. Add additive Alembic migration for missing indexes (**`M-1`**) and bound `regeneration_target` / retry history queries (**`H-6`**).
2. Stop truncating indexed text at 300K preview cap (**`H-5`**) and switch exports to UTC + row cap (**`H-6`, `L-4`**).
3. Optimize `DocumentIndex.remove()` / stage updates (**`M-6`**) and remove redundant `indices.exists()` call in `execute_search()` (**`M-4`**).
4. Replace N-request polling in `DocumentLibrary` with a single paged request (**`M-7`**).
5. Add `React.lazy()` route splitting in `App.tsx` (**`M-11`**) to cut the `870 kB` bundle.
6. Optimize `search_history` window query (**`M-2`**) and fix `SearchPage` abort/mode handling (**`M-8`**).

### Phase 3 — Quality, Testing & Cleanup
1. Clean up dead commented JSX, `calc(100% - 32px)` hack, and duplicated helpers (**`L-3`, `L-4`, `L-5`, `L-6`, `L-7`**).
2. Add Vitest + React Testing Library for critical frontend flows (**`M-10`**).
3. Expand Ruff rules (`B`, `UP`, `SIM`) and consider adding `mypy`/`pyright` (**`M-10`**).
4. Improve XML parsing (`defusedxml`) and streaming zip-entry size verification (**`M-5`**).

### Phase 4 — Pre-Production Hardening *(only if moving beyond single-user loopback)*
1. Add authentication, per-user ownership/ACL boundaries, and rate limiting (**`H-7`**).
2. Enable OpenSearch security plugin + TLS in Compose (**`H-7`**).
3. Sync document `status` / `format` / `created_at` into OpenSearch to eliminate the 65,536-ID `terms` filter cap (**`M-4`**).
4. Populate `section_name` headings during an intentional index rebuild (**`L-8`**).
