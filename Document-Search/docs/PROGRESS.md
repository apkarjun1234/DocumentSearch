# Project progress

## Document-scoped chat

- Removed the separate document picker in favor of typing `@` in the chat
  composer. The scope indicator now reflects mentioned documents and explains
  when they override a saved selection; saved selections remain removable.
  Frontend lint, build and 26 tests passed, and the desktop layout was checked
  in headless Edge. The existing bundle-size warning remains.

- Replaced the large context panel with a compact scope indicator and a
  searchable document-picker popover. Selected documents remain visible as
  removable chips. Frontend lint, production build and 26 tests passed; a
  headless Edge check confirmed the desktop layout. The existing bundle-size
  warning remains.

- The assistant response now displays its selected document snapshots, including
  for older messages when the preceding user message contains the scope. A
  completed response clears the conversation selection transactionally if it
  has not changed; failed and cancelled responses retain it. The composer
  refreshes the saved selection after the stream, including interruptions, and
  the selector now presents searchable, individually removable document chips.
- Verification: 117 backend tests, frontend lint/build and 25 frontend tests
  passed. A live PostgreSQL/OpenSearch/Ollama streamed response retained its
  document snapshot and cleared the selection; a headless Edge check showed
  the response scope and updated selector. Backend tests used an isolated
  environment rather than the lockfile. The running backend needs a restart.

- Fixed selected-document searches with no matching passages being hidden as
  unverified answers. New no-results responses carry a distinct status; the UI
  also recognizes the existing saved response without rewriting chat history.
  Verification: 20 focused backend tests, seven message-display tests, frontend
  lint/build and backend Ruff passed. The existing bundle-size warning remains.
  A headless Edge check of the reported saved conversation confirmed the
  no-results message is visible. The running backend still emits the legacy
  status and needs a restart to serve the new status; the frontend handles both.

- Added a migration for conversation selection snapshots and message retrieval
  scopes. Unavailable saved selections remain selected and block retrieval.
  Mentions override the conversation scope only for their message; retry uses
  the original message scope. Migration `0016_chat_document_context` was
  applied to the local PostgreSQL database.
- Scoped retrieval intersects the saved IDs with Ready documents before both
  keyword and vector candidate selection, and rechecks IDs when returning hits.
  Scoped chats bypass the global filename-listing shortcut.
- Added document-list selection and bulk selection, conversation selection
  controls, debounced @mention search, and saved per-message scope indicators.
  The existing paged API supplies Ready document metadata for both pickers.
- Verification in a separate Python 3.12 environment with non-lockfile
  dependencies: 116 backend tests passed; Ruff, frontend lint, build and 21
  frontend tests passed. The build retains its large-bundle warning. A live
  local PostgreSQL/OpenSearch/Ollama test used keyword fallback, verified scoped
  retrieval and SSE completion, and checked that its citation belonged to the
  selected document. A separate live hybrid-filter check used a vector read
  from the existing index rather than a newly computed query embedding. Browser
  interaction and live streaming interruption have not been verified. The
  already-running backend must restart to load these changes.

- 2026-12-11: Centered the search loading state in a dedicated results surface and kept updates with existing results compact and centered. Frontend ESLint, TypeScript and the Vite production build passed; the existing bundle-size warning remains. Browser visual verification remains pending.

- 2026-12-11: Made collapsed desktop navigation items circular for selected and hover states and stored the desktop collapse preference in localStorage, with a fallback when storage is unavailable. Mobile drawer behavior is unchanged. Frontend ESLint, TypeScript and the Vite production build passed; the existing bundle-size warning remains. Browser refresh and hover verification remains pending.

- 2026-12-11: Adjusted the split search preview to give the document more width and height, align the results region with the viewer, keep the selected result's header visible, and move preview download into the header. Frontend ESLint, TypeScript and Vite production build passed; the existing bundle-size warning remains. Browser verification of the revised split layout is pending.

- 2026-12-11: Updated search result cards to place download in the header and passage preview beside its excerpt. The preview now shares a responsive grid with results while search controls remain full width. Search and history filters can be collapsed without clearing their values. Frontend ESLint, TypeScript and the Vite production build passed; the existing bundle-size warning remains. Browser interaction, responsive layout and preview checks for this change remain pending.

- 2026-12-11: Adapted the supplied layered wave CSS for the green navigation background as a static decoration, with an ellipse fallback for browsers without CSS shape support. Frontend ESLint, TypeScript and the Vite production build passed; the existing bundle-size warning remains. Browser visual verification of the new wave remains pending.

- 2026-12-11: Refined the sidebar green background and brand mark; inspected the desktop Documents view in Edge. Investigated the prior missing-history result: the test clicked the Search tab, not the form submit button. Browser request capture confirmed automatic search sends `record_history: false`, explicit submit sends `true`, and PostgreSQL retrieval returned the explicit execution ID. An isolated entry displayed, reran and was deleted through the UI; remaining test history was removed individually. Empty search results and a filtered empty document result were observed. Reviewed the 20 prior viewport captures as a contact sheet; the table is container-scrolled at narrow widths. Folder import automation using a directory path did not populate the browser file input, so supported/unsupported and duplicate import remain unverified. Combined filters, pagination, loading, true empty library/history, error/retry, processing/failure, keyboard and dialog focus checks remain outstanding. ESLint, TypeScript and Vite build passed with the existing bundle-size warning. No backend or search behavior changed; redesign verification remains incomplete.

- 2026-12-11: Updated the shared document-format badge to use format-specific colors, symbols and folded-file labels, and added the layered green sidebar background from the supplied references. Frontend ESLint and the TypeScript/Vite production build passed (existing bundle-size warning). Inspected the desktop Documents page in headless Edge; HTML, JSON, Markdown, CSV and XLSX badges and the sidebar decoration rendered. Other formats and mobile rendering were not visually checked.

- 2026-12-11: Reviewed the four supplied DocuVault references and retained the existing uncommitted shared theme changes, which provide the green palette and control styling. Updated the navigation rail to use the reference's dark green treatment on desktop and mobile. Frontend lint passed; visual and responsive browser verification and the remaining page-by-page redesign are still needed.
- 2026-12-11: Refined each page against the reference layouts: dashboard cards and sections, document actions and fixed table columns, search form and result surfaces, and horizontal history rows. Retained the existing green theme, removed duplicated shared CSS and kept the existing search mode behavior. Frontend ESLint and the TypeScript/Vite production build passed; Vite reports the existing bundle-size warning. Local API health returned ready. Headless Edge could not connect to the local server in the sandbox; an elevated retry produced no screenshot. Viewport screenshots, interactive workflows, loading and error states, and visual comparison of the rendered pages remain unverified. The redesign is not yet complete.
- 2026-12-11: Captured live Edge screenshots at 375, 768, 1024, 1440 and 1920 CSS pixels with device emulation after resolving the browser sandbox/port issue. Compared the four desktop views and inspected mobile documents, search and history; corrected the shared full-width input, empty multi-select labels and history title order, and removed conflicting CSS declarations. No page-level horizontal overflow was reported in the 20 captured views; the mobile document table scrolls within its container. Browser checks opened a document preview, produced search results and a passage preview, opened and canceled a history deletion dialog, and opened mobile navigation. Keyword, semantic and hybrid API searches returned results without history writes. Frontend lint and TypeScript/Vite build passed; the existing bundle warning remains. Upload, folder import, download, deletion, all filter combinations, loading/error states and full visual comparison at every viewport remain unverified; screenshots are temporary. Reference artwork, top account controls and some iconography differ. Do not mark the redesign or phases complete yet.
- 2026-12-11: Removed superseded metric CSS declarations and sourced the document table header color from the shared theme. Captured fresh Edge screenshots at all five requested widths (C:\Temp\docuvault-final-*.png); automated measurements reported no page-level overflow. A uniquely named temporary TXT was uploaded through the browser, reached Ready, appeared in the document filter and automatic search results, opened in a preview, downloaded with expected content, and was deleted through the confirmation dialog. Cleanup removed the isolated fixture and checked its matching history. An attempted explicit history-creation check returned zero entries and remains unresolved. Frontend ESLint, TypeScript and Vite build passed; the existing bundle-size warning remains. Folder import, search mode selection through the UI (the existing UI has no selector), search history actions, comprehensive filter, keyboard, loading, empty and error states, and detailed visual inspection of every screenshot remain outstanding. Redesign is not complete.

| Milestone | Status | Evidence or next gate |
|---|---|---|
| Documentation | Complete | Requirements, architecture, stack, phase plan, repository standards, and README drafted. |
| 1. Local foundation | Complete | Lockfiles, build, browser, OpenSearch and local AI checks passed. PostgreSQL 19 accepted the application connection, Alembic reached head, and readiness returned HTTP 200 through Vite. |
| 2. Document library and ingestion | Complete | Document management, chunking, indexing, restart recovery, partial bulk failure retry, and index cleanup passed. Existing Ready documents were indexed. Format support expanded to PDF/DOCX/TXT/XLSX/CSV/MD/JSON/HTML/PPTX/XML/TSV with local verification. |
| 3. Document processing and indexing | Complete | Full review passed using supplied samples, actual embeddings, and OpenSearch; verified reindexing, restart and deletion. |
| 4. Hybrid Search and Search UI | In progress | Search modes, grouped results, pagination, and interface implemented. Full end-to-end verification remains pending. |
| 5. Search History Management | Planned | Persist completed searches and verify view, rerun, and removal. |
| 6. Integration, Testing and Documentation | Planned | Run the full Windows workflow and record measured performance. |

## Decisions

- 2026-12-09 — Target Windows CPU development with one in-process worker, durable PostgreSQL jobs, inline PDF and extracted-text previews, and planned Python-side RRF.
- 2026-12-10 — Choose import folders from the browser. The remaining MVP phases cover hybrid search, search history, and integration. Chatbot, RAG answer generation, and saved chat were removed from the current scope.

## Verification and blockers

### 2026-12-09 · Phase 1

- Python 3.12.10 was detected. This workspace has Node.js 26.14.0 and npm 11.21.3. The frontend targets the approved Node.js 22 baseline.
- Docker Compose configuration validation passed. Docker Engine denied access to its Windows named pipe, blocking OpenSearch startup and live cluster verification. Compose pins OpenSearch 3.3.2. [OpenSearch release artifacts](https://opensearch.org/artifacts/by-version/)
- The host PostgreSQL 19 service accepted TCP connections on port 5432. A passwordless SQL probe reached authentication and failed because no credentials were supplied. Database connectivity through SQLAlchemy and migration application remain unverified against the approved PostgreSQL 17 baseline.
- npm and PyPI connections were refused by the environment proxy. Offline npm resolution had no cached Emotion package, and offline uv resolution had no Alembic package. Neither lockfile could be generated. Python source and project TOML parsing, frontend JSON parsing, and the ESLint config syntax check passed. The frontend build and live frontend-to-API check and the backend runtime checks remain pending.
- The broader Phase 1 smoke checks for Docling, BGE embeddings, OpenSearch vector queries, Haystack, and Ollama remain pending. This application scaffold has no document or inference workflow.

### Phase 1 follow-up verification

| Check | Result |
|---|---|
| Dependency installation and lockfiles | npm 11.21.3 reports environment-configured offline mode and no cached Emotion metadata. uv 0.13.13 selected Python 3.12.10 and created the local virtual environment using `--no-cache` to avoid the inaccessible shared cache lock. The configured proxy refused the PyPI connection. Both installs and lockfiles remain blocked. |
| PostgreSQL and migrations | `pg_isready` passed at loopback port 5432. A read-only `SELECT 1` probe using the ignored `.env` connection settings reached PostgreSQL, which rejected the login. The running Windows service is PostgreSQL 19. Confirmation against PostgreSQL 17, SQLAlchemy connectivity, and Alembic migration execution remain pending. |
| Docker and OpenSearch | Compose v5.8.1 passed configuration validation. `docker compose up -d --wait` was denied access to Docker Desktop's Linux engine. Port 9200 was closed, so cluster health and vector checks remain pending. |
| Backend and API | Ruff, Alembic, and Uvicorn were unavailable in the incomplete environment. FastAPI liveness and readiness remain unverified. |
| Frontend | The build and lint commands reached their scripts but could not start TypeScript or ESLint. Vite startup, API proxy connectivity, and browser status indicators remain unverified. |
| Local AI smoke checks | Ollama was absent from PATH and port 11434 was closed. Docling, BGE, and Haystack/Ollama checks remain pending. |

### Existing configuration and sandbox follow-up

- FastAPI and Alembic both construct `Settings` with an absolute path to the repository-root `.env`. Confirmed one `DATABASE_URL` entry, UTF-8 without a BOM, a local `postgresql+psycopg` URL, and no process override. Found no malformed percent escapes or raw embedded at-sign in the user info. The settings library itself could not run because Python dependencies are unavailable. [Pydantic Settings](https://pydantic.dev/docs/validation/latest/concepts/pydantic_settings/)
- Probed the existing URI through the installed libpq, replacing only the SQLAlchemy driver qualifier for libpq syntax and keeping the credentials in memory. PostgreSQL rejected authentication before SQL could run. The exact server-side rule and reason are unverified. The probe did not alter the environment file, database, or credentials.
- SQLAlchemy 2.0 documents PostgreSQL 9.6+ and a psycopg 3 dialect. Psycopg's development documentation lists PostgreSQL 19, while its installation overview lists through 18. Verify the resolved stable psycopg build and Alembic baseline against the installed PostgreSQL 19 instance after dependency installation and successful authentication. [SQLAlchemy PostgreSQL dialect](https://docs.sqlalchemy.org/en/20/dialects/postgresql.html), [Psycopg installation guide](https://www.psycopg.org/psycopg3/docs/basic/install.html), [Psycopg support overview](https://www.psycopg.org/install/)
- npm offline mode comes from `NPM_CONFIG_OFFLINE` in the session. npm SSL verification remained enabled. uv's PyPI connection uses the configured loopback proxy on port 9, which refused the connection. The out-of-sandbox npm and uv install requests were rejected automatically because sandbox approvals are disabled. Host registry access could not be tested.
- Docker Desktop and its backend were running under the active `desktop-linux` context. Compose validation passed again. Docker Engine access through its Linux named pipe was denied. The out-of-sandbox Docker probe was rejected by the same approval policy, so host engine access remains unverified.

### Verification after the permissions update

- npm offline mode is no longer active. npm install and a clean npm dependency install succeeded, and `frontend/package-lock.json` was generated. The default host Node 26 triggered the project's Node 22 engine warning. Used Node 22.23.5 to run the frontend checks and dev server. ESLint, TypeScript, and the Vite 7.3.8 production build passed.
- uv installed the backend dependencies on Python 3.12.10 and generated `backend/uv.lock`. The lockfile check and Ruff passed. The resolved backend includes SQLAlchemy 2.0.59, psycopg 3.3.10, and Alembic 1.20.1. Alembic identified `0001_baseline` as the head and generated its upgrade SQL offline.
- SQLAlchemy loaded the same URL as the existing root `.env`, and the PostgreSQL server rejected password authentication through psycopg. The service-side authentication files are unreadable to this session. The live SQL probe and migrations remain blocked. No database settings or credentials were changed.
- Docker Engine 29.10.1 pulled OpenSearch 3.3.2 and Compose started the healthy container. The one-node cluster reported green. FastAPI liveness returned HTTP 200. The Vite proxy returned HTTP 503 with PostgreSQL unavailable and OpenSearch ready. Headless Edge displayed FastAPI Reachable, PostgreSQL Unavailable, and OpenSearch Ready.
- The isolated AI smoke environment installed Docling 2.157.0, Sentence Transformers 6.3.0, CPU PyTorch 2.15.0, Haystack 3.5.0, and ollama-haystack 7.2.3. Docling extracted a synthetic DOCX. Haystack generated the expected smoke response with local Ollama 0.40.21 and Qwen3-4B in 23.17 seconds, including model load. The model digest was `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`. The host reported 15.7 GiB usable RAM and roughly 0.4 GiB free during concurrent startup and downloads.
- Docling extracted a generated text-bearing PDF with OCR disabled in 70.38 seconds, including first-run layout-model setup. BGE revision `a5beb1e3e68b9ab74eb54cfd186867f64f240e1a` generated a 768-dimensional CPU embedding. OpenSearch indexed it, returned the expected vector hit, and the smoke test removed its temporary index.

### 2026-12-10 · Phase 1 completion

- SQLAlchemy and psycopg connected using the existing configuration. PostgreSQL 19.0 answered `SELECT 1`. Alembic applied the baseline to the previously unversioned database and reported `0001_baseline (head)`.
- OpenSearch restarted through Compose and reached healthy status. FastAPI liveness and readiness returned HTTP 200. The Vite page and its proxied readiness route returned HTTP 200, with both dependency flags true.
- Together with the recorded build, browser, vector, and local AI checks, these results complete Phase 1.

### 2026-12-10 · Phase 2 document management

- Applied `0002_documents` to PostgreSQL 19. Alembic reports the revision at head and detects no pending schema changes. PostgreSQL stores metadata and acts as the work queue. A single FastAPI worker extracts text or cleans up deleted originals and previews.
- Verified PDF, DOCX, and UTF-8 TXT uploads, byte-for-byte downloads, inline PDF range requests, and extracted-text previews with synthetic fixtures and temporary storage. Verified duplicate, invalid and oversized upload handling, failed UTF-8 extraction, retry, recursive import and reimport, preservation of source files, restart recovery, staging cleanup, and removal of managed files and database records.
- Backend Ruff and five storage regression tests passed. Frontend ESLint, TypeScript, and the production build passed on the Node 22 baseline. Headless Edge exercised upload, the Ready indicator, the preview dialog, the download link, and confirmed deletion through the running Vite and FastAPI servers.
- Search and indexing remain out of scope for this delivery. The broader Phase 2 acceptance criteria for chunking and indexing remain open.

### 2026-12-10 · Phase 2 implementation review

- Uploaded and recursively imported synthetic PDF, DOCX, and UTF-8 TXT into isolated PostgreSQL and local storage. Verified Ready status, persisted metadata and hashes, lists after restart, inline PDF ranges, extracted-text previews, and byte-exact downloads. Corrupt and image-only PDFs and invalid UTF-8 reached Failed. Empty, oversized, and unsupported inputs were rejected. Retry, concurrent deduplication, repeat imports, and an out-of-root Windows junction were exercised.
- Verified that delete hides records immediately, then removes original files, previews, and metadata. Simulated a file lock and confirmed other deletions finished and the locked file was cleaned up after release. Confirmed import originals were preserved and interrupted processing and staging were recovered on startup.
- Added document-route loopback host and Origin checks and a streaming multipart envelope limit. Verified that Vite preserves the browser host and that both length-declared and streamed oversized requests are rejected. Tightened managed-path checks and prevented a blocked cleanup from starving later deletions.
- Edge verified loading, a simulated list failure and reload, real import results, upload, duplicate feedback, preview, download bytes, deletion cancel and confirmation, and the Phase 1 service-status view. FastAPI liveness and proxied readiness returned HTTP 200 and OpenSearch was green.
- Ruff, eight pytest checks, lockfile and Alembic checks, ESLint, TypeScript, and the production build passed. npm production dependency audit and Python package audit reported no known advisories. The Python audit skipped the CPU-specific wheel identifiers, so their upstream package versions were checked separately.

The document-management review passed. At that point, indexing was still deferred.

### 2026-12-10 · Phase 2 completion

- Added BGE-tokenized chunks with PDF page ranges, DOCX source item references and headings, and TXT character offsets. Sentence Transformers generated normalized 768-dimensional CPU embeddings. OpenSearch stored both searchable text and vectors under deterministic per-document chunk IDs. Ready now follows successful bulk indexing and refresh.
- With temporary PostgreSQL and OpenSearch namespaces, verified all three formats reach Ready and retain previews and downloads. Verified source locators and a direct vector query. A deliberately partial bulk write was cleaned up and successfully retried. Restart recovery replaced a buffered stale entry without duplicate IDs. Deletion removed all chunks, managed files, and metadata while preserving import originals.
- Applied `0003_requeue_for_indexing` and restarted FastAPI. All six existing Ready documents were reprocessed and had visible index entries. The existing failed document kept its status. FastAPI readiness through Vite returned HTTP 200 with both dependency flags true.
- The uv lockfile check, Alembic schema check, Ruff, ten pytest checks, ESLint, TypeScript, and the Vite build passed.

### 2026-12-10 · Phase 3 document processing and indexing

- Reused Docling and the CPU BGE/OpenSearch pipeline. Added configurable chunk size and overlap and a Ready-document reindex command. Revision `0004_document_processing_stage` adds the stage field used by the API and document library. The existing OpenSearch mapping and indexed documents were preserved.
- With isolated PostgreSQL and OpenSearch storage, verified PDF, DOCX and UTF-8 TXT using 96-token chunks and 12-token overlap. All three reached Ready, retained their source locators, and had normalized 768-dimensional vectors. Direct OpenSearch BM25 and k-NN queries returned the expected fixture documents. Preview, download, and duplicate behavior passed.
- Verified persisted processing stages, reindexing an existing document, partial bulk failure cleanup and successful retry, restart recovery, and deletion of chunks, files, and metadata. A missing-original test also confirmed the extracting failure stage and removal of stale chunks.
- Ruff, 13 pytest checks, Alembic schema verification, ESLint, TypeScript, and the production build passed. The live service is at migration head and reports PostgreSQL and OpenSearch ready.

Phase 3 is complete for the requested processing and indexing scope.

### 2026-12-10 · Phase 3 implementation review

- Reindexed isolated copies of six existing Phase 2 records with their original IDs and files. The supplied corpus included two PDFs with text, two DOCX files, two UTF-8 TXT files, and one scanned PDF. The scanned PDF reached Failed without OCR. The supported records reached Ready, with verified stages, filenames, document and chunk IDs, PDF page locators, DOCX source references, and TXT character offsets. Previews, byte-for-byte downloads, and duplicate imports passed. Unsupported and empty uploads were rejected.
- Isolation totals before deletion were 9 processed documents, 7 indexed documents, and 19 chunks. The two Failed documents were the scanned PDF and an invalid UTF-8 control. All indexed vectors were finite, normalized, and 768-dimensional. Independently generated BGE output matched the stored vector for the retrieval fixture. Direct BM25 and k-NN queries found the expected source. The live `document-search-chunks-v1` index was green with 6 indexed documents and 6 chunks. Its active records, original file hashes, and index IDs agreed.
- Fixed a WordPiece boundary case that could exceed the configured chunk budget. The real BGE stress fixture produced 13 chunks at a 64-token limit with configured overlap. Added index mapping validation and confirmed against a separate real index that an incompatible mapping is rejected before deletion.
- OpenSearch accepted and rejected items in the same real bulk request. A controlled cleanup outage left a durable PostgreSQL cleanup job. After restart the worker removed the partial writes, and Retry restored the full index with stable IDs. Reprocessing an interrupted job kept the same chunk IDs. Final deletion removed all test records, files, and chunks and preserved the import originals.
- The available worker batches embeddings in groups of 16 and reuses the Docling converter and BGE model. The isolated review process had an observed peak working set of about 1.6 GiB during the sample run. No new dependencies were added. Ruff, 14 pytest checks, uv lockfile verification, Alembic schema checks, frontend ESLint, TypeScript, and Vite build passed. FastAPI liveness and Vite-proxied readiness returned HTTP 200 on migration `0005_index_cleanup`.

The mandatory Phase 3 checks passed.

### 2026-12-10 · Phase 3 repeat verification

- Replayed the supplied corpus and failure controls in isolated storage, with copies of six Phase 2 records retaining their original IDs and managed bytes. A longer DOCX derived from a supplied file produced 25 chunks and 23 verified same-section overlaps of 11 tokens under the 64-token chunk limit. The TXT boundary stress case stayed within that limit. The scanned PDF and invalid UTF-8 records failed as expected, and unsupported and empty uploads were rejected.
- Before cleanup, 10 documents were processed, 8 were indexed, and 44 chunks had finite, normalized 768-dimensional BGE vectors. Direct OpenSearch keyword and k-NN queries found the expected documents. A real mixed-success bulk request and controlled cleanup outage exercised durable cleanup and retry. Restart recovery kept stable chunk IDs, and deletion emptied the test index, PostgreSQL records, and managed files.
- The live `document-search-chunks-v1` index remained green with 6 indexed documents and 6 chunks. Independently compared all six indexed passages against the managed originals, including PDF page bounds and exact TXT offsets. Edge rendered the live library and healthy service status. Ruff, 14 pytest checks, the uv lockfile check, Alembic validation, ESLint, TypeScript, and the Vite build passed.
- The repeat review required no code or dependency changes. The earlier WordPiece size fix, mapping guard, and durable cleanup remained effective. Phase 3 stays complete.

### 2026-12-10 · Browser folder import

- Replaced the configured server scan with the browser folder picker and reused the existing upload API, size validation, content-hash deduplication, and indexing worker. Revision `0006_document_relative_path` stores optional folder-relative paths as metadata. Disk paths remain generated from document IDs.
- Headless Edge opened the folder input and verified cancellation, an empty selection, nested PDF and TXT import, upload progress, duplicate skips, invalid uploads, failed UTF-8 processing, and byte-exact downloads. A separate DOCX upload verified relative metadata and indexing. A traversal request returned HTTP 422, and an individual upload kept its relative path empty.
- Verified PostgreSQL metadata against managed-file hashes and real 768-dimensional OpenSearch vectors. Test deletion removed rows, managed files, and chunks while preserving the selected originals. Ruff, 24 pytest checks, Alembic validation, frontend ESLint, TypeScript, and the Vite build passed.
- Updated the remaining MVP plan to Phase 4 Hybrid Search and Search UI, Phase 5 Search History Management, and Phase 6 Integration, Testing and Documentation. Phase 4 remains planned.
- Replaced inline library notifications with five-second MUI snackbars. Edge verified that opening and cancelling the folder picker stay quiet and an import result dismisses automatically. Import details are available from the result snackbar. ESLint, TypeScript, and the Vite build passed.
- Added a shared MUI theme, bottom-right snackbars, and document action icons with tooltips and accessible labels. Edge verified the snackbar position, the icon controls, and horizontal table scrolling on a narrow viewport. ESLint, TypeScript, and the Vite build passed.
- Fixed document column sizing and kept horizontal overflow inside the table. Edge verified that long names and status text leave column widths stable, and checked both pages at 320, 375, 768, and 1280 pixels. Preview and delete dialogs fit on mobile. ESLint, TypeScript, and the Vite build passed.

### 2026-12-10 · Expanded document format support

- Centralized format support in `backend/app/documents/formats.py` and frontend `frontend/src/features/documents/api.ts` (extensions + accept list + filename validation). Added backend validation/parsing for TXT, MD/Markdown, CSV, TSV, JSON, XML, HTML/HTM, XLSX, and PPTX (plus existing PDF/DOCX). Docling handles PDF/DOCX/PPTX/XLSX/HTML; Python-native extractors handle TXT/MD/CSV/TSV/JSON/XML/HTML text fallback and structured flattening.
- Extraction preserves structure where applicable: CSV/TSV rows keep header->value pairs, XLSX keeps sheet names + header->value rows, JSON keeps key paths, XML keeps element paths/attributes, HTML keeps visible title/headings/text and strips script/style/noscript/template/svg/math.
- Safety/validation: UTF-8 text enforcement, malformed JSON/XML rejection, XML DTD/entity blocking, OOXML zip member path/expanded-size checks, empty-file checks, configured max upload size. Existing duplicate detection, retry, delete cleanup, and status pipeline reused.
- DB migration `0007_widen_document_format` widened `documents.format` to `varchar(8)` (applied in local DB to head). Existing search pipeline unchanged (chunks/embeddings/index already format-agnostic).
- Verification (local services running on 8000/5173/9200/Postgres): uploaded/indexed sample `txt, md, csv, tsv, json, xml, html, xlsx, pptx` plus existing `pdf, docx`; all reached Ready, preview/download returned expected content types, keyword searches found each uploaded sample. Semantic/hybrid spot checks returned expected newly-supported docs (xlsx/json/xml/html). Duplicate upload returned 409. Malformed JSON/XML/empty CSV/invalid UTF-16 TSV rejected (422); script-only HTML accepted then failed extraction with actionable error. Cleanup deleted test docs.
- Automated checks: `pytest -q` (45 passed), `ruff check .` passed, frontend `npm run lint` passed, `npx tsc --noEmit` passed, `npm run build` passed (existing Vite chunk-size warning remains).

### Phase 4 implementation in progress

- Added keyword, semantic, and hybrid modes, RRF, Ready-document filtering, document grouping, and pagination over a bounded configurable candidate window. Added the search page with highlighting, previews, and downloads.
- Live keyword, phrase, filename, natural-language semantic and hybrid requests returned results. Empty query validation, a keyword with no matches, document pagination, and simulated empty-index and OpenSearch-connection failures passed. Ruff and 24 backend tests passed. Frontend lint, TypeScript, and build passed, with Vite reporting a bundle-size warning. Full browser and upload/delete search scenarios remain pending.
- Consolidated library, search, and service-status notifications into a shared bottom-right snackbar provider and hook, with five-second dismissal and the existing folder-import details action. Persistent document failure reasons and loading/empty states remain visible as workflow state.
- Diagnosed the search HTTP 404: the running FastAPI process predated the search route. Restarted the project backend; its OpenAPI schema now includes the route, a live keyword search returned four documents, and the Vite proxy returned HTTP 200. Readiness reports PostgreSQL and OpenSearch ready. ESLint, TypeScript, and the Vite build passed; the existing bundle-size warning remains. Browser interaction verification for the shared snackbar remains pending.
- Extracted the duplicate library and search preview dialogs into a shared frontend component; ESLint, TypeScript, and the Vite build passed. At the user's request, backed up managed files under ignored `data/documents-before-reset-20261210`, ran Alembic downgrade to base and upgrade to head, and restarted FastAPI. The database is at `0006_document_relative_path` with zero documents; Alembic check, readiness, the empty document list, and an empty keyword search passed. The existing OpenSearch index was not reset; its old entries are filtered by the empty database.
- Enabled multiple selection in the document upload picker. Selected files use the existing sequential upload and validation flow, with progress and a snackbar summary and details. ESLint, TypeScript, and the Vite build passed; browser multi-file interaction has not been verified.
- Evaluated all three search modes against six existing indexed PDF, DOCX and TXT samples, plus a newly uploaded and deleted synthetic TXT. The six shared labeled queries returned their expected document at rank 1 in all modes; an additional paraphrase ranked first in semantic and hybrid. Empty queries returned 422, pagination returned distinct documents, and new/deleted visibility and sample previews passed. The first semantic query took 9,985 ms including model load; warm measured requests took approximately 58–96 ms. Full rankings and times are in [SEARCH_VERIFICATION.md](SEARCH_VERIFICATION.md).
- Fixed quoted keyword phrases so the analyzed phrase is required; a negative phrase query returned no results. Added keyword and deterministic RRF tests. Ruff, 27 pytest checks, frontend ESLint, TypeScript and the Vite build passed. Semantic and hybrid searches returned all six documents for an unrelated query, so relevance filtering is unresolved; a threshold needs a larger labeled corpus. Filtering after the bounded candidate window can also reduce recall when stale or non-Ready index entries dominate. Browser interaction and the remaining outage and large-corpus checks are not verified. Phase 4 remains in progress.
- Follow-up: added a 34-query labeled calibration set and configurable 0.76 semantic OpenSearch score cutoff, applied before RRF. Semantic recall was 24/24 with 10/10 negative queries empty, versus 0/10 empty before filtering; the same set selected the threshold, and 13/37 returned results were labeled irrelevant. Keyword and hybrid still return false positives for common-word-only matches (7/10 negatives empty). Added Ready-ID filtering inside both retrieval queries; live direct k-NN filtering passed, but saturation and race checks remain. Cold model loading took 173 seconds; warm medians were about 183 ms for semantic/hybrid. A backend with an unavailable OpenSearch endpoint returned 503 and the normal backend returned 200. Ruff, 27 pytest checks, frontend lint and build passed. Headless browser launch was rejected by execution policy, so requested browser and same-instance recovery verification remain open. Full metrics and limitations are in [SEARCH_VERIFICATION.md](SEARCH_VERIFICATION.md). Phase 4 is not complete and Phase 5 is not ready.
- Follow-up: a separate 19-query validation set over the same six documents exposed common-word false positives and semantic recall limitations; no keyword alternative was adopted because tested `minimum_should_match` and English search analysis sharply reduced calibration recall. Added a model-initialization lock and an eight-thread test. An isolated real OpenSearch saturation test passed in all modes with 230 chunks and a limit of 10, using a substituted query encoder. Stopping and restarting OpenSearch produced HTTP 503 then 200 from the same backend. Local-only model profiling and a manual browser checklist are recorded in [SEARCH_VERIFICATION.md](SEARCH_VERIFICATION.md). Ruff, 28 pytest checks, frontend ESLint, TypeScript and the production build passed; Vite reported its bundle-size warning. Browser automation remains unavailable and broader independent documents, model readiness, search precision and remaining saturation checks remain open. Phase 4 is not complete.
- Added 30 synthetic business fixtures across PDF, DOCX and TXT, with distinct calibration and validation questions. A real BGE/OpenSearch/RRF/cross-encoder experiment improved validation Top-1 from 21/30 to 26/30 and Top-3 from 28/30 to 29/30, with 29/30 retrieval recall in both and median latency rising from 216.9 to 312.2 ms. Negative rejection remained 3/5 and irrelevant results remained 213/242. Added optional bounded hybrid reranking, disabled by default, with pinned model and no cross-encoder score cutoff. Background model loading, local-first cache use, status fields and frontend feedback were added; keyword search remained available during a live loading check. Both models reached Ready with reranking enabled, and live Keyword, Semantic and Hybrid `P1` requests returned the expected document. An isolated 231-chunk test verified multi-chunk grouping, pagination and a status change during retrieval. Ruff, 48 backend tests, frontend lint, TypeScript and build passed, with the existing bundle-size warning. Manual browser verification remains outstanding; see [SEARCH_VERIFICATION.md](SEARCH_VERIFICATION.md). Phase 4 remains in progress.
- User reports that the five requested browser searches returned the expected results, including the no-match query, and that preview and download work. Other manual checklist items remain unconfirmed; search relevance limitations remain open. Phase 4 remains in progress.
- Added a backward-compatible paged document endpoint and automatic end-of-list loading for documents and search, including loading indicators, snackbar errors, retry controls, empty states and manual Load more fallbacks. Page fetching stops after the last page; active document statuses are checked separately. The legacy document list remains available. Ruff, 49 backend tests, frontend lint, TypeScript and the production build passed. The paged and legacy endpoints returned consistent live results through Vite. Browser scrolling and failure interactions remain to be manually verified; the existing Vite bundle-size warning remains.
- Removed the search mode selector. The Search page now uses the API's default Hybrid mode, shows model initialization status, and retains automatic pagination. API clients can still specify a mode. A Vite-proxied search without a mode returned HTTP 200; frontend lint, TypeScript and build were checked. Manual browser verification of the revised controls remains pending.
- Applied the supplied DocuVault reference to the existing frontend using a centralized warm-paper, forest-green and terracotta theme, responsive navigation rail, refined document and search surfaces, shared format badges, a preview header and loading skeletons. Existing document and search handlers were preserved. Frontend ESLint, TypeScript and the Vite build passed; live Vite-proxied readiness, paged document listing, search, preview and download returned successful responses. Vite's bundle-size warning remains. Browser visual, responsive and workflow verification is pending; the named reference fonts use local fallbacks when not installed. Search-history scope requires clarification and has not been implemented. Phase 4 remains in progress.

### Phase 5 search history in progress

- Added migration `0008_search_history`, PostgreSQL history metadata and indexes, paginated/filterable/sortable history endpoints, deletion, clear-all, recent searches and a history page. The single-user frontend assigns execution IDs for idempotent retries; page requests do not create history. Writes run after the search response and failures do not change successful search results. History stores no passages or embeddings.
- Applied the migration and verified Alembic head/schema. Live PostgreSQL/API checks covered Keyword, Semantic and Hybrid, successful zero-result searches, duplicate execution IDs, deliberate repetitions, later pages, invalid queries, filtering and history pagination. An isolated API instance with unavailable OpenSearch returned 503 and created no PostgreSQL history entry. History records survived a FastAPI restart. A temporary indexed TXT appeared in a search and disappeared after deletion; rerunning the same query used the current index and produced a new history record. Test documents and test history entries were removed individually. SQLite integration tests covered history-write failure isolation, invalid/failed searches, filters, sorting, date boundaries, individual deletion and clear-all. Ruff and 52 backend tests passed; frontend lint, TypeScript and production build passed with the existing bundle-size warning.
- **Not verified:** persistence across a PostgreSQL server restart, browser interactions and responsive accessibility of the new history page, and end-to-end search latency impact. Avoided restarting the shared PostgreSQL service during an active workspace session. The prior Phase 4 manual and search-relevance gaps remain open. Phase 5 is not marked complete; Phase 6 has not started.
- Combined search and history into one responsive workspace: search and history filters sit on the left, history appears on the right, and passage preview temporarily replaces history. Existing history filters, pagination, rerun, deletion and clear-all remain available. The shared preview frame is reused by the document library. Frontend ESLint, TypeScript and production build passed; Vite retained its bundle-size warning. Browser interaction and responsive accessibility still require manual verification; Phase 5 remains in progress.
- Replaced the search tabs with a single search/history workspace, hid search-mode terminology and selection from the UI, and changed document and history actions to icon controls with accessible names and tooltips. Added URL-based Dashboard, Documents and Search navigation with desktop collapse and a mobile drawer. Dashboard cards use existing service, document and history APIs. Frontend lint, TypeScript and build passed; direct Vite requests to all three routes and dashboard data endpoints returned HTTP 200. Manual browser testing of route refresh, navigation, responsive layouts and workflows remains pending. Phase 4 and Phase 5 verification gaps remain open.
- Simplified the dashboard to show an overall workspace message and document, search, and history information, removing the technical service list. Search readiness messages now use user-facing language. The existing health API still supplies the readiness information. The Vite-proxied dashboard data checks, frontend lint, TypeScript and production build succeeded; the existing bundle-size warning remains. Browser verification remains pending.

- 2026-12-11: Integrated Tailwind CSS v4 through Vite without Preflight, with tokens sourced from the existing MUI palette and aligned responsive breakpoints. Refined shared surfaces, navigation, inputs, focus styles, dashboard and search layouts while retaining the existing handlers and workflows. Frontend lint, TypeScript and production build passed; the existing bundle-size warning remains. Node 26 was used in this session although the project declares Node 22.12?22.x; verification on the supported Node version and manual visual, responsive, keyboard and workflow checks remain outstanding. Phase 4 and 5 verification status is unchanged.

- 2026-12-11: Refined the Tailwind/MUI presentation with branded navigation, dashboard metric icons, responsive page headings, shared cards, search excerpts and action states. No workflow or API changes were made. Frontend lint, TypeScript and production build passed with Node 26; the existing Vite bundle-size warning remains. Visual, responsive, keyboard and end-to-end workflow checks in a browser remain outstanding. Existing phase verification status is unchanged.

- 2026-12-11: Added dashboard brand links, a client-side root redirect and unknown-route view, plus a React error boundary with reload and dashboard recovery. Existing API error handling remains unchanged. Frontend lint, TypeScript and production build passed; browser interaction and error-boundary recovery still need manual verification. SPA hosting must continue to serve the entry point for frontend routes.

- 2026-12-11: Added a frontend recovery page for backend connection failures and HTTP 500/502/504 responses. A retry checks the existing liveness endpoint; dependency-specific 503 responses retain their existing handling. Frontend lint, TypeScript and build passed. With the backend stopped, the Vite liveness proxy returned HTTP 500. Browser rendering, retry after restart and injected HTTP 500 remain to be verified manually. The existing Vite bundle warning remains.

- 2026-12-11: Added Search and Search history tabs with URL query state, back/forward support and a selected-tab indicator. Rerunning history opens the Search tab and retains existing preview and history controls. Frontend lint, TypeScript and production build passed; browser verification remains pending, and the existing bundle-size warning remains.

- 2026-12-11: Added bounded, keyboard-focusable scroll regions for the document table and search results, keeping automatic loading controls within their scroll containers and the document table header sticky. Frontend lint, TypeScript and production build passed. Browser checks of scrolling, automatic pagination and responsive sizing remain pending; the existing bundle-size warning remains.

- 2026-12-11: Refined shared document previews with a reusable header, a readable text surface and loading/error recovery; PDFs retain the native viewer and page links. Frontend lint, TypeScript and production build passed, and a live ready non-PDF preview returned HTTP 200 with text/plain content. Browser, PDF and responsive preview verification remain pending; the existing bundle-size warning remains.

- 2026-12-11: Reduced shared input size, typography and table cell padding, and tightened dashboard, document, search, history and preview spacing. Frontend lint, TypeScript and production build passed; responsive and visual browser checks remain pending. The existing Vite bundle-size warning remains.

- 2026-12-11: Tightened sidebar padding and menu row height, reduced dashboard metric card and icon sizes, and compacted recent-search rows and secondary text. Frontend lint, TypeScript and production build passed; visual confirmation against the supplied screenshot remains pending.

- 2026-12-11: Added a shared labeled input used across search and history filters. Labels remain above and left aligned; inputs show contextual placeholders, and existing field state and handlers are preserved. Frontend lint, TypeScript and production build passed. Browser visual checks remain pending; the Vite bundle-size warning remains.

- 2026-12-11: Applied the same auto-filter pattern to search history. Query text debounces 300 ms; date and sort changes apply immediately and flush pending text. The Apply button was removed, the filter row uses the shared responsive grid, and an invalid date range suppresses the request with an existing actionable message. Frontend ESLint, TypeScript, and the Vite production build passed (existing bundle-size warning remains). Browser feel remains unverified.
- 2026-12-11: Made filter and search inputs auto-apply with debouncing and removed the documents Apply button. The document library debounces text search by 300 ms and applies status/format changes immediately, flushing the current text when a select changes. The search page debounces query and filter changes by 450 ms and auto-runs while the model is ready; automatic requests send `record_history: false` so only explicit searches enter history, and previous results stay visible during automatic refresh. Filter rows align controls to the input baseline. Backend verification: Ruff and 55 pytest checks passed. Frontend ESLint, TypeScript, and the Vite production build passed (existing bundle-size warning remains). Browser feel and visual alignment remain unverified.
- 2026-12-11: Fixed page-width flicker when opening Select menus. The theme already reserved a stable scrollbar gutter; MUI popups also locked body scroll and added right padding, double-compensating and shifting content. Menus and popovers now use `disableScrollLock` via theme defaults so the reserved gutter stays constant. Frontend ESLint, TypeScript, and the Vite production build passed (existing bundle-size warning remains); visual confirmation in a browser is pending.
- 2026-12-11: Added document-library filtering and richer search filters. `GET /documents/paged` accepts a name/path `search` query and repeated `status`/`formats` values; the library page exposes matching search, multi-select status and format inputs with apply/clear controls and a filters-specific empty state. `POST /search` accepts optional `document_ids` and `formats`, applied to the Ready-document eligibility set before keyword and semantic retrieval; the search form adds multi-select document and format filters. Invalid filter values return actionable 422 responses. Backend filters are covered by pagination and search tests. Verification: Ruff, 54 pytest checks, frontend ESLint, TypeScript, and the Vite production build passed (existing bundle-size warning remains). Browser interaction of the new filter controls remains unverified.

- 2026-12-11: Completed a frontend layout and stability audit without touching backend APIs, schemas, workflows or dependencies. Documents, search and history filter rows now use container-width-driven `repeat(auto-fit, minmax(...))` grids so they reflow correctly inside the split search preview instead of squeezing fixed columns; clear-filter actions stay aligned to the final column. The document table right-aligns its Actions header with the actions, and names, paths and error text use single-line ellipsis with native titles while status chips truncate safely, keeping row height and column widths stable across pagination and filtering. Long document-filter options wrap inside a width-capped select menu instead of stretching it. Search history keeps the previous cards visible with a top progress bar during refetch instead of blanking the list, normalizes card and empty-state padding, and centers pagination. Preview frames use a shorter mobile height so dialogs stay inside the viewport. Frontend ESLint, `tsc --noEmit` and the Vite production build passed (existing bundle-size warning remains); backend Ruff and 55 pytest checks passed. Manual viewport checks at 320/375/768/1024/1280/1440/1920 and live browser dropdown/flicker behavior remain unverified.

- 2026-12-11: Changed multi-select filters to commit when the menu closes instead of on every checkbox toggle. Document status/format and search document/format selections now update locally while open and request new data once on close; unchanged selections skip the request, and clearing search filters still triggers a refresh. Query text keeps its debounce, and single-value controls stay immediate. Added a disabled "No ready documents" option when the search document filter has no choices. Empty states for filtered documents, search results and search history remain in place. Frontend ESLint, `tsc --noEmit` and the Vite production build passed (existing bundle-size warning remains). Browser interaction remains unverified.

- 2026-12-11: Search now sends `document_ids` and `formats` only when those filters have values; with no selection the request omits both and the backend searches every Ready document. This applies to manual searches, automatic filter/query searches, rerun-from-history and recent-search chips. Frontend ESLint, `tsc --noEmit` and the Vite production build passed (existing bundle-size warning remains). Browser interaction remains unverified.

- 2026-12-11: Diagnosed the report that selected search filters still returned PDFs and other files. The running Uvicorn process was stale: its OpenAPI `SearchRequest` schema lacked `document_ids`, `formats` and `record_history`, so those fields were ignored and every Ready document was searched. No code change was needed. Restarted the backend on port 8000 with the documented command; health reported PostgreSQL, OpenSearch, embedding and rerank ready, and the schema now lists all filter fields. Live checks confirmed AND semantics: a keyword search with one HTML document and `formats: ["html"]` returned only that document, `formats: ["pdf"]` returned only PDFs, and hybrid searches with the same filters also stayed within the selected document/format.

### Phase 6 AI Chat in progress

- Approved scope changed from Integration to local AI Chat plus a new Phase 7 integration phase. Ollama is running and `qwen3:4b` is installed.
- Added configurable Ollama settings, conversation/message/source SQLAlchemy models, Alembic revision `0009_ai_chat`, reusable async Ollama provider, and initial conversation/status/message streaming endpoints using the existing hybrid retrieval implementation with normal search-history recording disabled.
- **Not complete:** frontend Chat UI, cancellation/regeneration/retry, generation concurrency control, robust citation validation, actual model response verification, migration application, full API tests and documentation verification remain. The current streaming prototype needs a concurrency-safe token accumulator before it is suitable for use. Phase 6 remains in progress; Phase 7 has not started.

For each phase, add the date, environment and versions, checks run, results, and unresolved blockers. Mark a phase complete after its [acceptance criteria](PLAN.md) pass.

### 2026-12-11 � Phase 6 backend recovery

- Repaired the chat SSE route after an earlier editing operation introduced literal line breaks inside quoted event strings. The resulting unterminated string syntax error prevented backend import/startup. No prior tracked version of the untracked chat module exists in Git history, so unrelated worktree changes were preserved and the route was repaired in place.
- Fixed ORM response serialization with Pydantic `ConfigDict(from_attributes=True)` on conversation, message and source views. Added regression coverage for conversation creation and nested ORM relationship serialization. The reported HTTP 500 was caused by validating SQLAlchemy entities as Pydantic models without attribute loading enabled.
- Hardened stream correctness: validate source IDs before sending citation fragments, including citations split across model tokens, and persist exactly the same filtered text emitted in SSE. Capped the assembled source chunks at configured `RAG_TOP_K`, instructed Qwen to answer concisely without exposing deliberation, and enforce configured cross-conversation generation concurrency. Failed retrieval no longer commits an orphan user message; a regression check covers this recovery path.
- Added local Ollama/RAG configuration keys to `.env.example`; no credentials or `.env` values were changed. Alembic remains at `0009_ai_chat` head; PostgreSQL inspection confirmed all three chat tables, expected indexes, and cascading foreign keys. No migration replay or data reset was performed.
- Verification: Python compileall and Ruff passed; backend suite passed (58 tests). Live conversation create/list/detail/rename/message-list/delete passed, invalid UUID returned 422, and health/OpenSearch/PostgreSQL/Ollama/Qwen checks passed. Actual Qwen3-4B response generated from indexed leave-policy documents; first observed generation took 231,178 ms, cited retrieved source metadata, and concatenated SSE delta text exactly matched both completed event and persisted assistant content. This pre-hardening sample exposed excessive answer verbosity and more retrieved sources than configured; the bounded context and concise prompt changes are awaiting a post-restart live rerun. A Windows PowerShell web request aborted the first streaming attempt and correctly persisted a cancelled partial response; a streaming HTTP client then completed successfully.
- Frontend lint, TypeScript and production build passed before the final small chat-page completion/reload adjustment; rerun those checks after the adjustment. Existing Vite bundle-size warning remains. Browser interaction, cancellation recovery through the UI, regeneration/retry, full conversation search/grouping/actions, and complete responsive chat workflows remain unverified/incomplete. Phase 6 remains in progress; do not start Phase 7.

### 2026-12-28 � Document library date filters and exports

- Added a fixed-width Date Created column using the existing `created_at` metadata, rendered consistently in UTC as `DD MMM YYYY`. Existing newest-first ordering remains unchanged.
- Added From Date and To Date filters to the existing server-side filter model and infinite-scroll URL. Backend applies inclusive calendar-day bounds, validates reversed ranges, and combines dates with name/path, status and format filters.
- Added full-result PDF and Excel endpoints using the same query construction as the list. Exports include document name, type, creation date, byte size, status and relative path; PDF includes title, export date and selected date range with repeated headers across pages. Excel cells contain native date values, useful widths, a styled header, freeze pane and autofilter. No list page limit is used for exports.
- Added ReportLab and XlsxWriter as explicit backend dependencies and refreshed `backend/uv.lock`. Frontend download buttons show progress, disable for empty/loading/invalid-range states, use descriptive dated filenames and report export errors through the shared snackbar.
- Verification: backend Ruff and compileall passed; all 62 backend tests passed. New integration tests cover from-only, to-only, combined and reversed ranges, combined search/status/format filters, a 25-row result spanning multiple list pages, complete XLSX rows and native Excel date values, and PDF signature/content response. Frontend lint, TypeScript and production build passed; Vite retains the existing large-bundle warning.
- Browser interaction and visual checks remain pending. The currently running local backend predates these API changes and OpenSearch is unavailable in the local Docker context, so live database export requests were not used as verification; endpoint behavior was exercised through FastAPI integration tests with an isolated SQLite database. No database schema or existing records were modified.

- Live verification update (2026-12-28): Restarted FastAPI so the new routes are loaded. The live PostgreSQL list returned 2 documents for 11 Dec 2026, 17 documents for `to_date=2026-12-11`, and 0 for `from_date=2026-12-12`; reversed dates returned 422. Combining filename search `search`, ready status, HTML format, and the 11 Dec range returned the two matching HTML documents. PDF and XLSX downloads returned HTTP 200, correct MIME types, and dated filenames. The XLSX contained native datetime cells; an empty-range XLSX also returned a valid workbook. OpenSearch was green and application health reported PostgreSQL, OpenSearch, embedding, and reranker ready.
- Headless Edge rendered dashboard, documents, search, and history at configured 375, 768, 1024, 1440, and 1920 window widths. The Documents mobile screenshot showed one-column filters and stacked actions. A browser layout measurement reported `scrollWidth == clientWidth` (no document-level horizontal overflow); table overflow remains contained in its scroll region.

### 2026-12-28 · Search page date filters and multi-select usability

- Removed the Search page's document-selection control, its document-list fetch/state, and the search request's `document_ids` field and eligibility filter. It was only used by that removed UI; the format filter and all retrieval modes remain available.
- Added From Date and To Date inputs using the shared labeled date input. Search requests carry `from_date` / `to_date`; the API filters the PostgreSQL Ready-document set by `created_at`, with an inclusive lower date and an exclusive next-day upper boundary so the complete To Date is included. Reversed ranges are rejected with HTTP 422 and shown inline/in a snackbar on explicit submission. Date filters combine with format filters and preserve the existing result grouping and infinite-scroll flow.
- Updated the format multi-select with a visible checked/unchecked MUI checkbox on each option, a selected-count value, bounded scrollable menu, and Select all / Clear all actions. Selecting options remains local until the menu closes, preserving the existing single-refresh behavior.
- Verification: targeted search tests passed (10 tests); Ruff passed; frontend lint, TypeScript check and production build passed (existing Vite large-bundle warning remains). Tests cover date-only and combined date/format filtering, end-of-day inclusion, Ready-only eligibility, invalid ranges, and unsupported formats. Browser interaction was not manually verified in this run.
- Live search-date check (2026-12-28): the backend currently listening on port 8000 is an older process. Its OpenAPI schema has `document_ids` and lacks `from_date` / `to_date`; posting those fields is accepted but ignored by that old schema. The code and tests include the new date eligibility filtering, but it is not active in the running service until the backend restarts. An in-session process stop/restart command was blocked by the execution policy, so the service was left running. Restart it with the documented backend command, then confirm OpenAPI shows `from_date` and `to_date` and no `document_ids` before relying on date filtering.
### 2026-12-28 · Search date-filter investigation and safeguards

- Traced the UI to `SearchExecution` and confirmed date changes call the debounced search path; the submitted request carries `from_date` / `to_date`, and infinite-scroll reuses the submitted request. The Vite proxy sends `/api` to port 8000. No frontend cache layer is involved; page-one success replaces the previous response.
- Confirmed live port 8000 is still served by PID 5932, started at 10:17 on 28 Dec. Its OpenAPI schema has `document_ids` but no date fields, so Pydantic ignores posted date values. This is why date-filter requests accepted by that process produce unfiltered results. The attempted in-session process restart was rejected by the execution policy; no alternate process-control method was used.
- Checked PostgreSQL: `documents.created_at` is the source timestamp (`timestamptz`) and the Documents page formats it in UTC. Current records span 10, 11, and 28 Dec. OpenSearch mapping intentionally has no creation timestamp; retrieval applies the PostgreSQL-filtered Ready document IDs to both BM25 and k-NN, before RRF. No OpenSearch timestamp mapping is required for this architecture.
- Added structured, content-free backend logs for received date bounds, eligible document counts and final grouped result counts. Reused one UTC date-condition helper both before OpenSearch retrieval and in a final PostgreSQL status/date recheck, preventing an out-of-range indexed hit from leaking into any mode.
- Actual source-path verification against the live PostgreSQL database and OpenSearch index (using the current source code directly, with the optional reranker disabled for this retrieval check) for query `backup policy retention`: Keyword returned 8 without dates, 6 through 10 Dec, 2 from 11 Dec, and 6 on 10 Dec only. Semantic returned 1, 1, 0, and 1 respectively. Hybrid/RRF returned 8, 6, 2, and 6 respectively. The source therefore applies the range correctly across all three retrieval modes. End-of-day inclusion is covered by an integration fixture at 23:59:59 UTC.
- Automated backend search tests pass for empty/from-only/to-only/both/reversed dates, combined format filtering, all three retrieval modes, shared OpenSearch eligibility filters, pagination request propagation, and rejection of an out-of-range hit during final PostgreSQL revalidation. Live HTTP verification remains blocked until the existing port-8000 process is manually stopped and the updated backend is started; do not treat the currently served UI/API as fixed yet.- Final checks after the safeguards: all 62 backend tests passed, Ruff passed, frontend ESLint/TypeScript/build passed. Page-one searches now clear previous results immediately before the new request, while later infinite-scroll pages retain the submitted search filters. Live port 8000 still exposes the old schema because PID 5932 (start time 10:17:32) remains active; end-to-end HTTP/UI verification on the served app is pending replacement of that process.
### Search history deduplication and metadata enhancement (2026-12-28)

- Search history now persists canonical format filters and document creation-date bounds alongside query, mode, result count, duration, and latest timestamp. Query identity uses Unicode NFKC normalization, case folding, collapsed whitespace, mode, sorted normalized formats, and both date bounds.
- Added Alembic revision `0010_search_history_deduplication`. It backfills identity data for existing records and gives each old row a unique storage key; it does not delete historical rows. The newest legacy row becomes the canonical atomic-upsert target. API listings return one latest row per identity; deleting a displayed identity removes its equivalent legacy duplicates, while unrelated history is preserved.
- Search execution records filter metadata. PostgreSQL and SQLite use conflict-upsert against a unique dedupe key so simultaneous equivalent requests update one row. Repeated searches update the original query spelling, metrics, filters, and timestamp. Different modes, formats, or date ranges remain separate.
- The History page now shows search mode, results/no-results status, count, duration, timestamp, and any format/date filters; long format lists can expand. It includes a mode filter and a unique-search count. Recent Searches uses the same unique API result and restores the saved query, mode, formats, and dates when rerun.
- Verification: backend suite passed (65 tests), including normalization, distinct filter/mode identities, concurrent writes, latest-record updates, legacy duplicate preservation/listing, deletion of an equivalent-search group, and existing pagination/error behavior. Ruff passed. Frontend ESLint, TypeScript, and production build passed (existing Vite bundle-size warning remains).
- Live Alembic migration remains pending: current development DB is at `0009_ai_chat`, and the old backend process is still using the database. Applying `0010` while it remains active would cause its old history inserts to fail because it does not provide the new non-null identity columns. The process stop action was blocked by the session execution policy, so no migration or data change was attempted. Manual browser verification and live API verification after migration/restart remain pending.- Migration safety correction: because legacy history did not store format/date filters, migration 0010 now assigns every pre-migration row its own legacy identity. This preserves and continues to show all existing rows rather than incorrectly merging searches that might have had different filters. The canonical dedupe/upsert rule applies to new entries with known filter metadata. This supersedes the earlier sentence in this progress entry that described assigning a canonical identity to the newest legacy row.
### 2026-12-28 · Search history 503 recovery

- Diagnosed `GET /api/v1/search-history` returning 503 `database_unavailable`: the live backend exposed the new `HistoryView` columns, but PostgreSQL was still at `0009_ai_chat` and `search_history` only had the original six columns. The ORM select therefore failed on missing migrated fields.
- The initial migration attempt rolled back because the revision string exceeded the existing Alembic `version_num` column width (32 characters). Shortened the revision to `0010_history_dedupe` and applied it successfully. Alembic now reports `0010_history_dedupe (head)`; the history table has the new format/date/identity columns.
- Live verification through Vite: `GET /api/v1/search-history?page=1&page_size=100&sort=newest` returned HTTP 200 with 24 entries and all new response fields. A keyword search for `leave` with `record_history=false` returned HTTP 200 and 3 results, first `leave_policy.pdf`; no verification search was added to history. The API process and health remained available during the additive migration.
- Backend test and frontend lint/build results from the current implementation are in the search-history implementation section; repeat after this final revision-length correction to ensure clean checks.
### 2026-12-28 · Search history duplicate display correction

- Root cause: searches created before filter metadata was added were stored as separate rows. The app correctly preserved those historical rows because it could not know whether their old filters differed; this made repeated queries such as `leave` appear multiple times in both Search History and Recent Searches.
- Added and applied Alembic revision `0011_history_groups` on top of `0010_history_dedupe`. It assigns legacy records a common display identity using normalized query and mode only, without deleting or changing their stored query, timestamp, result count, duration, or filter-unknown flag. New searches continue to use the full identity (query, mode, formats, and dates), so searches with different known filters stay distinct.
- Both Search History and Recent Searches consume the same grouped history API. Live request through Vite returned HTTP 200 with 3 displayed groups (`leave`, `gh`, `as`) from 24 preserved stored legacy rows. The current development database reports Alembic head `0011_history_groups`.
- Updated history UI to identify legacy grouped entries, explain that original filters are unavailable when rerunning them, and warn that deleting a legacy group removes its grouped historical rows. No old rows were silently removed.
- Verification: `uv run --locked pytest -q` passed (65 tests); `uv run ruff check app tests` passed; frontend ESLint passed; the production build (which runs `tsc --noEmit`) passed. The standalone `typecheck` npm script is not defined. Existing Vite bundle-size warning remains. Browser screenshots were not captured in this run; refresh both Search tabs to verify the visual result.
- Limitation: historical searches with the same normalized query and mode cannot be separated by their original filters because those filters were never persisted. They are grouped as one visible legacy entry; rerunning such an entry cannot restore unknown filters.
### 2026-12-28 · Unified document upload dialog

- Replaced the separate Upload documents and Import folder actions with one Upload button that opens a responsive MUI dialog. The dialog supports multiple file selection, directory selection, file/folder drag-and-drop, and adding files and folders into the same queue.
- Added recursive directory-entry traversal for browsers that expose the WebKit directory drag-and-drop API. Folder picker and dropped-folder paths are normalized and sent through the existing multipart upload endpoint as relative-path metadata; generated managed storage paths and backend validation are unchanged.
- Added duplicate-selection prevention, file type/size display, per-file pending/uploading/uploaded/skipped/failed states, removal, total count and size, aggregate progress, and retry for failed requests. Upload requests remain sequential and reuse the existing duplicate detection and supported-format checks. Empty folders and unsupported folder-picking browsers receive an in-dialog message.
- Verification: frontend ESLint passed; `npm.cmd run build` passed, including `tsc --noEmit` (the existing Vite bundle-size warning remains). Document API regression tests passed (21 tests) for HTTP boundaries, storage and pagination. No backend code or API contract changed. Browser drag-and-drop interaction was not manually exercised in this run.
- Limitation: byte-level transfer progress is not exposed by the existing Fetch-based upload helper; the dialog reports per-file activity and overall file completion instead. Directory selection and recursive folder drop depend on browser support for `webkitdirectory` and `webkitGetAsEntry` respectively.
### 2026-12-28 · Repository dashboard redesign

- Replaced the service-status home screen with a responsive repository dashboard. It shows total documents and bytes, UTC upload counts for today and this month, upload count over the last seven days, inferred folders, upload activity with a 7/30-day selector, format distribution, storage mix by format, processing/failure counts, recent documents with preview/download, largest files, and functional upload/browse/search actions.
- Added `GET /api/v1/dashboard/summary?days=7|30`. Aggregates run in SQL, return at most eight recent and five largest document metadata rows, and exclude documents marked for deletion. The dashboard reuses the existing upload dialog, document preview, download endpoint and application route navigation. SVG/CSS visualizations use existing React/MUI and add no chart dependency.
- Data limitation: documents have `created_at` but no `updated_at`, so the dashboard labels the requested recent-modification KPI as “Recently added.” There is no durable upload/update/delete event log; the activity panel says this plainly rather than inventing events. Folder count is inferred from unique ancestors in stored `relative_path` metadata. No storage quota exists, so only consumed storage is displayed.
- Verification: full backend suite passed (66 tests), including the new dashboard aggregation/range test; Ruff passed. Frontend ESLint and production build (with `tsc --noEmit`) passed; the existing Vite bundle-size warning remains. The development server currently running on port 8000 returned HTTP 404 for the new endpoint because it predates this change; restart FastAPI to activate it. Browser visual and interaction verification was not performed.

### 2026-12-28 — AI Chat gap assessment, ChatGPT-like implementation, and verification

- Completed the Phase 1–10 AI Chat audit and implementation; the structured assessment, status classifications, file evidence, roadmap, and limitations are recorded in [AI Chat verification record](AI_CHAT_VERIFICATION.md).
- Backend: added additive migration `0012_chat_actions` (applied; head `0012_chat_actions`), request-id idempotency and parent-message versioning, bounded conversation history, cancellation/race-safe partial persistence, retry/regenerate endpoints, source retrieval endpoint, source format/section metadata, and reasoning-channel suppression in `OllamaProvider`/`ReasoningFilter`. Reused the existing `execute_search` hybrid retrieval with `record_history=False` and validated `[S#]` citations before SSE emission and persistence.
- Frontend: replaced the prototype with a persistent conversation workspace (search, date grouping, pagination, rename/delete with confirmation, URL/localStorage selection, per-conversation drafts), robust incremental SSE parsing, generation stages, stop/retry/regenerate/copy controls, message timestamps, scroll-position guards, Markdown/GFM and code-copy rendering, clickable `[S#]` source cards opening `DocumentPreviewDialog`, and Ollama status feedback. Final stream-recovery fix reconciles optimistic messages from the database after aborted or failed streams and parses trailing SSE fragments by field prefix.
- Verification: `ruff check app tests` passed; `pytest -q` passed 72 tests; frontend `npm run lint` and `npm run build` (`tsc --noEmit && vite build`) passed with the existing Vite bundle-size warning. Live `/api/v1/health` ready and `/api/v1/chat/status` reported `qwen3:4b` available. Integrated live RAG run with real indexed passages produced a grounded 6-source answer, no reasoning prefix leakage, and exact SSE/completion/persistence equality (TTFT 141,904.8 ms, total 157,736.0 ms on local CPU); temporary verification conversation deleted.
- Remaining gaps: manual browser interaction/responsive accessibility checks, section headings in the index (source `section_name` is null), tokenizer-accurate prompt budgeting, LLM follow-up query rewriting, syntax highlighting, and CPU generation latency. Single-user loopback MVP has no authentication or per-user ownership boundary; do not expose it to untrusted networks.

### 2026-12-28 — AI Chat startup 503 and analysis-leak fixes

- Diagnosed `503 model_loading` ("The search model is still loading. Try keyword search meanwhile.") on "Summarize the employee leave policy.": chat ran `execute_search(mode="hybrid")` while FastAPI loads the BGE embedding model in a background thread at startup, and the error text assumed a user-selectable keyword mode that chat does not expose. `/chat/status` now reports `embedding_status`, chat waits up to 20 s for readiness and otherwise falls back to `mode="keyword"`, emitting `retrieval_mode` in the SSE `retrieval` event; the UI reflects the fallback and renders clean HTTP error messages instead of raw `detail` objects.
- The same live question exposed a second defect: with 6 hybrid sources, Qwen3:4b spent the 1,024-token output budget in unmarked analysis and never reached the answer boundary. Removed the contradictory `/no_think` prompt suffix (retaining `think: false` and `ReasoningFilter`) and raised default `AI_MAX_OUTPUT_TOKENS` to 2,048 in `config.py` and `.env.example`.
- Restarted the local backend so the changes are active. Live rerun of the exact question with hybrid retrieval and 6 real sources completed with a clean grounded Markdown answer and `[S#]` citations (227.6 s on local CPU); temporary verification conversation deleted.
- Verification: Ruff passed; 74 pytest tests passed (new keyword-fallback, status, and cancellation-aware readiness-wait tests); frontend ESLint, TypeScript check and Vite production build passed. Manual browser interaction/responsive checks and the earlier CPU latency and section-heading limitations remain.

### 2026-12-28 — AI Chat provider cleanup on cancellation

- Fixed `aclose(): asynchronous generator is already running` observed when a chat stream was interrupted: `await_or_stop` now cancels and awaits its pending operation in `finally` on every exit path (including outer SSE task cancellation) before returning, and `provider.stream(...).__aiter__().aclose()` tolerates an interrupted close without converting a cancellation into a failed message.
- Added regression tests for outer-cancellation cleanup and mid-stream client disconnect (asserting cancelled persistence, lock release, and no generation-failure log).
- Restarted the local backend and verified a live cancel after the first SSE delta: `/cancel` returned 202, the stream ended with `cancelled`, the database stored `cancelled`, the temporary conversation was removed, and the backend log had no cleanup errors.
- Verification: Ruff passed; 76 pytest tests passed; frontend ESLint, TypeScript check and Vite production build passed.

### 2026-12-28 — Preparing-answer progress bar width

- Removed the `maxWidth: 280` cap from the assistant generating-state `LinearProgress` in `ChatPage.tsx` so it spans the full width of the message column; no behavior or API changes.
- Verification: frontend ESLint, TypeScript check and Vite production build passed (existing bundle-size warning remains).

### 2026-12-28 — AI Chat latency analysis, streaming progress, and readability polish

- Audited `codex-session-01a25ab5-a9d3-7670-af7f-73185359db49.md` and current chat code: measured retrieval took ~118 ms while TTFT reached 141.9–227.6 s on local CPU because `qwen3:4b` on Ollama 0.40 emitted long unmarked reasoning preambles before `</think>` even with `think: false`, held silently by `ReasoningFilter`. Default `OLLAMA_KEEP_ALIVE=5m`, `AI_CONTEXT_WINDOW=8192`, `RAG_TOP_K=6`, `chunk_limit=3`, and `.env` `SEARCH_RERANK_ENABLED=true` added extra CPU/RAM overhead on the 16 GB host.
- Backend optimizations: lowered defaults in `backend/app/config.py` and `.env.example` to `OLLAMA_KEEP_ALIVE=30m`, `AI_CONTEXT_WINDOW=4096`, `RAG_TOP_K=4`, `RAG_MAX_CONTEXT_CHARS=8000`; reduced chat retrieval `chunk_limit` from `3` to `2`; refined system prompt for scannable answers (direct 1–2 sentence summary, concise bullets, brief conflict note when needed); added `on_progress` tracking in `OllamaProvider.stream` plus 2 s SSE `progress` heartbeats and `execution_time_ms` in `completed`/`cancelled` events without breaking cancellation cleanup or `AsyncIterator[str]` compatibility.
- Frontend readability & UX polish in `frontend/src/features/chat/ChatPage.tsx`: fixed user-bubble contrast (`primary.main` with `primary.contrastText` instead of dark text on `primary.light`), replaced raw blue citation links with green `[S#]` pill badges scoped per message ID (`source-<messageId>-<S#>`), added collapsible Sources with compact preview chips (auto-expanded while waiting for the first token, collapsed once answered, auto-expanded and highlighted on inline citation click), added live elapsed timer and CPU progress guidance during generation, displayed `execution_time_ms` and retrieval-mode chip, tightened Markdown/table typography, and changed desktop chat height to `100dvh`.
- Verification: Ruff passed (`app tests`); `pytest` passed **77 tests** (including new hidden-reasoning progress callback test); frontend ESLint, TypeScript check (`tsc --noEmit`), and Vite production build passed (existing >500 kB bundle warning remains).
- Switched local AI chat to `qwen2.5:3b` (pulled 1.9 GB via Ollama; unloaded `qwen3:4b`, reducing resident RAM from 3.2 GB to 2.2 GB on the `i7-1165G7` 16 GB CPU-only host). Root cause verified: installed `qwen3:4b` Modelfile hardcodes `<think>\n` and burned 180/186 tokens (97%) in hidden analysis even for `"What is 2+2?"` (`think: false` and raw `</think>` prefill were ignored).
- Fixed streaming bug in `backend/app/chat/provider.py`: `ReasoningFilter` previously buffered the entire response waiting for `<think>`/`</think>`, which would block streaming on non-thinking models. `OllamaProvider._uses_thinking_channel()` now enables `think: false` and unmarked-prefix classification only for thinking-first model families (`qwen3`, `deepseek-r1`, `qwq`), while non-thinking models like `qwen2.5:3b` stream every token immediately.
- Updated defaults in `backend/app/config.py`, `.env.example`, and local `.env` (`OLLAMA_MODEL=qwen2.5:3b`, `OLLAMA_KEEP_ALIVE=30m`, `AI_CONTEXT_WINDOW=4096`, `RAG_TOP_K=4`, `RAG_MAX_CONTEXT_CHARS=8000`, `SEARCH_RERANK_ENABLED=false`).
- Live benchmarks on host CPU: simple `"What is 2+2?"` dropped from **14.86 s warm / 20.43 s cold** (`qwen3:4b`) to **1.10 s warm / 5.01 s cold** (`qwen2.5:3b`, 16.85 tok/s). Streaming RAG benchmark via `OllamaProvider.stream()`: **TTFT 3.07 s, total 9.48 s, 102 real-time chunks** (down from 141.9 s TTFT / 1m 52s–3m 48s total on `qwen3:4b`).
- Verification: Ruff passed (`app tests`); `pytest` passed **78 tests** (including new immediate-streaming test for non-thinking models). Restart FastAPI on port 8000 to activate the updated `.env` and provider code.
- Sources display update: in `frontend/src/features/chat/ChatPage.tsx`, the Sources section (both document chips and excerpt cards) is now hidden while an assistant response is `pending` or `generating` and renders **collapsed by default** once the response completes (expanding on toggle or inline `[S#]` citation click). Verified with frontend ESLint, `tsc --noEmit`, and Vite production build (existing >500 kB chunk warning remains).
- AI Chat UI/UX redesign (frontend presentation only; zero backend/API/logic changes): rebuilt `frontend/src/features/chat/ChatPage.tsx` as a seamless edge-to-edge workspace with refined sidebar rail, hairline-separated header with model status pill, open editorial AI messages (`780px` reading column) with streaming caret, compact forest-green user bubbles, hover-reveal message actions with copy checkmark feedback, modern elevated composer with green focus ring and circular send/stop controls, and responsive desktop/tablet/mobile behavior. Added zero-dependency syntax-highlighted `frontend/src/features/chat/CodeBlock.tsx` (language header + Copy/Copied state) and scoped `frontend/src/features/chat/chatMarkdown.css`. Preserved 100% of existing behavior including hidden-while-generating / collapsed-by-default Sources. Verified: ESLint, `tsc --noEmit`, and Vite production build passed (existing >500 kB chunk warning remains; manual browser visual check pending).
- Audit Phase 1 reliability & bug fixes:
  - `C-1`: Added `include_full_text` on `execute_search` and excluded `full_text` from `/api/v1/search` JSON responses (`backend/app/search/routes.py`); RAG now reads full chunk text up to `min(2000, budget)` via `_execute_rag_search` (`backend/app/chat/routes.py`) while Search UI keeps ~360-char snippets.
  - `H-1`: Guarded `to_date < date.max` in `backend/app/documents/routes.py` and `backend/app/search/routes.py` to prevent `OverflowError` HTTP 500s.
  - `H-2`: Added `route_class=DocumentRoute` to `backend/app/dashboard/routes.py` for loopback Host/Origin CSRF protection.
  - `H-3`: Added `recover_interrupted_generations(engine)` in `backend/app/chat/routes.py` and wired it into FastAPI lifespan startup (`backend/app/main.py`) to mark orphaned `pending`/`generating` chat messages as `failed`.
  - `H-4`: Updated `frontend/src/services/apiFetch.ts` to trigger `BACKEND_UNAVAILABLE_EVENT` only on network errors or `502`/`504`, not transient HTTP `500` responses.
  - `M-3`: Reused `contains_pattern()` with `escape="\\"` in `chat/routes.py` `list_conversations()`.
  - `L-1`: Fixed `Loading preview?` → `Loading preview…` (`frontend/src/components/DocumentPreviewDialog.tsx`) and `Checking?` → `Checking…` (`frontend/src/components/BackendAvailability.tsx`).
  - `M-12`: Added `codex-session-*.md` to `.gitignore`.
  - Verification: Ruff passed (`app tests`); `pytest` passed **82 tests** (4 new regression tests covering dashboard Host/Origin checks, `date.max` + `full_text` exclusion, startup chat recovery, and wildcard escaping + RAG full text); frontend ESLint, `tsc --noEmit`, and Vite build passed (existing >500 kB chunk warning remains). Restart the running FastAPI backend to activate the backend fixes.

### 2026-12-30 — OpenSearch connection recovery (Search and AI Chat)

- Root cause: a standalone `opensearch1` container with the security plugin/TLS enabled and no mounted volume was listening on port `9200` (returning empty replies on HTTP and `401 Unauthorized` on HTTPS), while `.env` and an uncommitted change in `backend/app/config.py` pointed `OPENSEARCH_URL` to `https://127.0.0.1:9200`. FastAPI's unauthenticated `OpenSearch` client failed TLS verification (`CERTIFICATE_VERIFY_FAILED`), causing `/api/v1/health` to return `503` with `opensearch: false` and both Search and AI Chat retrieval to fail with `503 search_unavailable`.
- Fix: reverted `opensearch_url` in `backend/app/config.py` and `OPENSEARCH_URL` in `.env` to `http://127.0.0.1:9200`; stopped (without deleting) `opensearch1`; started the project Compose service (`docker compose up -d --wait`), restoring the `document-search_opensearch-data` volume (`document-search-chunks-v1` green with 49 chunks); restarted FastAPI on `127.0.0.1:8000`.
- Verification: `ruff check app/config.py` passed; OpenSearch cluster reported `green`; `/api/v1/health` (and Vite proxy at `127.0.0.1:5173/api/v1/health`) returned `200` with `postgres: true`, `opensearch: true`, `embedding_model: "ready"`, and `rerank_model: "disabled"`; keyword search (`record_history: false`) returned 3 documents (`239.97 ms`); hybrid search (`record_history: false`) returned 7 documents (`leave_policy.pdf`, `search_documents.html`, `01_Apex_Global_HR_and_Leave_Policy_2026.pdf`); AI Chat SSE RAG emitted `retrieval` in `hybrid` mode with 4 cited sources and the temporary conversation was deleted. Note: a leftover unrelated/uninspectable listener remains on `0.0.0.0:8000` (PID 21240, absent from `tasklist`), while the restarted FastAPI serves `127.0.0.1:8000`.
# AI chat attribution work in progress

- Reviewed the interrupted chat retrieval and attribution changes. Independent
  questions no longer inherit history solely because they begin with “why”,
  “when”, or “how much”; candidate sources are not shown as attributed during
  streaming. Preserve search result order when selecting context.
- Attribution is an estimate based on cited claim length and lexical overlap,
  with minimum overlap and numeric consistency requirements. It cannot prove
  entailment and may decline valid paraphrases. The additive migration restores
  indexes dropped by the preceding migration, including on existing databases.
- Verification: frontend ESLint, TypeScript/Vite production build, and Vitest
  passed (3 tests). The build reports a large bundle warning. Backend pytest and
  Ruff could not run: the existing virtual environment references an inaccessible
  Microsoft Store Python installation; a separate Python interpreter also cannot
  read or execute some existing virtual-environment packages due to access denied.
  Database migrations, live OpenSearch/Ollama integration and source accuracy
  against a live corpus remain unverified. Do not mark this work complete until
  those checks and the backend test suite pass.
- Follow-up: Ollama can omit inline citations; previously this discarded every
  uncited claim. Uncited claims now receive estimated attribution only for a
  strong sentence-level lexical match with consistent numbers and negation and
  no near-tied match in another document. This is not an entailment guarantee.
  Focused standalone smoke checks passed for uncited matches, normalization,
  numeric and negation conflicts, ambiguity, and wrong citations. Frontend lint
  and production build passed. A live hybrid search returned leave-policy files
  among other candidates. End-to-end chat using the changed backend and the
  backend pytest suite remain unverified; old messages lack discarded candidates.
- Inventory and partial-attribution follow-up: ordinary content questions skip
  obvious multi-row file inventories, and filename matches in inventory text
  are not accepted as proof of a named file's contents. Matching checks each
  passage for compatible numbers and negation. Partially matched answers use
  status `partial`; the UI explains that some claims lack links and labels
  unresolved citations. Existing stored messages cannot recover discarded
  retrieval candidates. In an isolated Python environment, 95 backend tests
  passed; chat backend Ruff, frontend lint, production build, and 3 frontend
  tests passed. The isolated dependencies are not the project lockfile, and
  a live regenerated chat response with these changes remains unverified.
- Source contribution indicators now use circular progress rings with the
  percentage inside. Frontend ESLint and the production build passed; the
  existing large-bundle warning remains.
- Reduced contribution rings from 48 to 36 pixels; frontend ESLint passed.

## Audit Activity

- Added an independently written audit event table, document and processing
  snapshots, explicit search events, and chat lifecycle events. File inventory
  summaries are browser-reported; internal chat retrieval is not a user search.
  Events contain search queries but exclude chat and document content. Writes
  are bounded and best effort, so this is not a tamper-proof compliance log.
- Added filtered/paginated activity APIs, date-scoped summary, streamed CSV
  with formula protection, and the responsive Audit Activity page. Applied
  migration `0015_audit_activity` to the local database; in-process API checks
  against PostgreSQL returned 200 for list, summary, and CSV. The existing server
  must reload or restart to serve the new router.
- Frontend lint, production build, and Vitest passed; the bundle-size warning
  persists. Backend tests were run in an isolated Python environment because the
  project virtual environment remains inaccessible: 100 passed. Tests cover
  filters, pagination, date summary, CSV injection, search outcomes, document
  preview/download/delete outcomes, and chat lifecycle. This environment does
  not use the committed lockfile; live full-stack interaction after restart
  remains unverified.
- Audit filters now use the shared labeled controls, validate UTC date ranges,
  and offer clearer loading errors and retry. The upload dialog closes after a
  fully successful upload and stays open for skipped or failed files. Frontend
  lint and production build passed; Vitest passed 6 tests, including successful,
  skipped, and failed upload-dialog behavior. The bundle-size warning remains.
- Activity details and CSV export now present labeled, user-readable fields
  without internal IDs or raw JSON; CSV formula protection remains in place.
  Removed the duplicate dashboard Quick Actions section and corrected its audit
  activity link. Frontend lint, production build, 7 frontend tests, and 5 audit
  backend tests passed. The backend must reload for the updated CSV format.
- Removed the additional details column from audit CSV exports. The dashboard
  now loads up to five recent audit events with empty, error, and retry states.
  Frontend lint, build, 9 frontend tests, and 5 audit backend tests passed; the
  production bundle-size warning remains.
- Dashboard cards now align in a responsive grid, recent documents show five
  rows, and the table fits desktop widths while allowing scroll on small screens.
  Frontend lint, build, and 9 frontend tests passed; the bundle warning remains.
- Recent activity now displays as a responsive row-by-row list. Frontend lint
  and the production build passed; the existing bundle-size warning remains.
- Chat search failures now display a readable message in new and previously
  saved responses. Verified 14 chat backend tests, backend Ruff, frontend lint,
  production build, and 11 frontend tests. The existing bundle warning remains.
- After a database reset or external deletion, Chat now clears a stale active
  conversation only when its conversation or document-context endpoint reports
  `conversation_not_found`; temporary failures remain retryable. Frontend lint,
  production build, and 29 frontend tests passed, including both not-found races
  and a transient context failure.
- Fixed broad questions about explicitly mentioned spreadsheets: selected file
  mentions no longer pollute retrieval terms, and unverified model drafts can
  fall back to verbatim structured rows from the selected indexed passages. A
  read-only check of the reported inventory workbook returned three rows. Backend
  Ruff and 120 tests, frontend lint/build and 29 tests passed. The backend tests
  used an isolated environment; live chat after reload remains unverified.
- All-documents spreadsheet questions now use the same bounded row fallback as
  selected-document questions, but require a direct query-term match in each
  retrieved passage. Both paths returned the three current inventory rows and
  correct source in isolated conversations using the live index results and local
  model. Backend Ruff and 120 tests passed in the isolated environment; the
  running application still needs a backend reload to serve the change.
- Broad policy-listing questions now query current Ready-document filenames and
  label matches as unverified candidates; they do not invent passage sources or
  percentages. PDF-style inventory excerpts are filtered from ordinary RAG
  context. Verified the reported question against local PostgreSQL, 103 backend
  tests in the isolated environment, chat route Ruff, frontend lint, build, and
  11 frontend tests. Filename matches are incomplete and do not classify content;
  content-grounding remains heuristic, and live chat after backend reload is
  still unverified. Existing saved answers are unchanged.
- Investigated a leave answer whose first claims match a separate leave-policy
  file. Current retrieval included a saved search-results page copying those
  passages, creating ambiguous attribution. Recognizable search UI exports are
  now excluded from ordinary RAG context but remain available for explicit
  search-report questions. Re-evaluating the saved answer against current index
  passages matched both policy files; historical candidate context was not
  stored, so its original model inputs cannot be proven. Chat route Ruff and
  104 backend tests passed in the isolated environment. Attribution remains an
  estimate and live regeneration after backend reload remains unverified.
- Fixed attribution of citations placed at the beginning of a sentence and of
  cited claims combining two adjacent source sentences. A replay of the
  reported answer against current indexed passages matched both relevant policy
  documents; some claims remain unverified. The original discarded candidates
  cannot be recovered from saved history. Backend Ruff and 106 tests passed in
  the isolated environment; live generation after reload remains unverified.
- Replaced the visible chat model identifier with AI Chat status labels, without
  changing model configuration. Frontend lint and production build passed.
- Audit Activity table now fits desktop widths and uses a bounded, keyboard
  accessible scroll area with a sticky header; small screens retain horizontal
  scrolling. Frontend lint, production build, and 11 frontend tests passed.
- Chat now buffers model text while streaming progress, and replaces responses
  with an insufficient-evidence message when claim matching is unavailable or
  partial. Cancelled and failed drafts are not persisted as answers; earlier
  unverified responses remain available behind an explicit warning and are
  omitted from future model context. Coverage is heuristic and cannot prove
  factual correctness. Backend Ruff and 109 tests, frontend lint, production
  build, and 14 frontend tests passed. Verification
  used an isolated Python environment; live generation after reload remains
  unverified.
- For unverified generated answers, chat can now show matching verbatim source
  excerpts instead of returning no useful information. Direct query-term matches
  are required; percentages describe the share of displayed excerpt characters,
  not model contribution. A read-only check against the current `Textiles` index
  selected the GreenThread report and confirmed its excerpt is exact. Backend
  Ruff and 110 tests, frontend lint, production build, and 15 tests passed; live
  generated chat after backend reload remains unverified.
- Partially matched answers now retain independently supported claims as one
  response, omit unmatched claims, and show an omission notice; direct excerpts
  remain the fallback when no complete claim matches. A live local model check
  using current leave-policy passages returned a filtered answer with both
  policy files; lexical evidence checks remain estimates. Backend Ruff and 111
  tests, frontend lint, build, and 16 tests passed in the isolated environment.
- Extractive fallback now combines complete, verbatim document sentences into one
  concise response, rather than showing separate truncated source blocks. It
  labels the text as quoted and keeps excerpt-share percentages separate from
  model attribution. The live `Textiles` index produced complete sentences from
  the GreenThread report. Backend Ruff and 112 tests, frontend lint, build, and
  16 frontend tests passed; live chat after backend reload remains unverified.
# Document library selected actions

- Added a row action that creates a chat scoped to that document, alongside bulk chat, ZIP download, and confirmed deletion for selected Ready documents. Bulk deletion reports partial failures and retains failed selections. The ZIP endpoint validates every requested original, handles duplicate filenames, and preserves per-document download audit events.
- Verification: focused document selection UI tests (3 passed), frontend ESLint and production build passed; bundle and document pagination backend tests (4 passed) and Ruff checks passed using a separate local Python environment because the existing Windows Store Python could not be started in the sandbox. The production build reports the existing large bundle warning.

- Simplified the selection toolbar: the header checkbox selects loaded Ready documents and clears the selection, while the chat, download, and delete buttons share consistent styling.

# OCR integration (verification in progress)

- Added PNG and JPG/JPEG upload and directory-import formats, image validation and a 40-megapixel limit. PDF and image extraction use Docling's local RapidOCR pipeline with English recognition and ONNX Runtime; structured chunks continue through the existing index and retrieval pipeline. The lockfile resolves Docling 2.157.0, RapidOCR 3.10.1 and ONNX Runtime 1.32.0. OCR model artifacts may require a first-run download. Images currently preview as extracted text; download retains the original.
- Verification: backend suite passed 130 tests. Frontend lint, build and 31 tests passed. Local Docling/RapidOCR conversions extracted text from the supplied PNG, JPEG, scanned PDF and text PDF, and from both pages of a mixed PDF assembled from the latter two. The existing full Ruff check reports pre-existing issues in extraction.py and storage.py; checks on the other changed Python files pass. End-to-end upload, search and chat integration verification remains outstanding.
# Audit remediation: Phase 1 (in progress)

- Structured extraction now keeps indexing content past the previous preview, spreadsheet row/column and JSON/XML node truncation limits. The preview remains bounded. Explicit safety ceilings fail processing instead of silently indexing a partial extraction; spreadsheet formulas without cached values are retained. Incomplete Docling conversion statuses fail processing.
- Upload validation rejects XML DTDs and entities with defusedxml at the first parsing boundary. Search returns an actionable 503 for a missing index when Ready documents are eligible. The library shows selection count, allows clearing hidden selections and blocks bulk operations while selections are hidden or filters are pending.
- Verification: 144 backend tests passed in a separate temporary Python environment; frontend suite passed (32 tests), focused selection suite passed (4 tests), frontend lint and production build passed, and Ruff passed for the changed backend files. The frontend build retains its large-bundle warning. A frontend test initially timed out during concurrent checks and passed when rerun. The temporary Python environment is not the project's locked environment.
- Remaining: restart the running backend with these changes and validate actual ingestion, OCR and search before reindexing existing documents. Existing Ready documents may retain the old truncated index. Phase 2 has not started because Phase 1 deployment/reindex and live validation are pending.
# Document indexing progress

- Added nullable per-document chunk counts and migration `0017_document_index_progress`. The worker counts chunks before indexing and records completed chunks only after successful bulk writes. The document library shows a circular percentage for chunk indexing and an indeterminate indicator before counts are available. Counts reset on retry, reindex, recovery, failure, deletion, and completion.
- Verification: 146 backend tests passed in an isolated Python environment, focused document UI tests passed (5), frontend lint and production build passed, and Ruff passed for changed backend files. The production build still reports a large-bundle warning. The additive migration was applied to the configured local database; Alembic reports `0017_document_index_progress (head)` and the document API remains reachable. A backend restart and live processing check are still required to exercise the new worker and API code.
# Audit remediation: Phase 2 search result semantics

- Search retains existing ranked retrieval and response fields, and adds candidate scope, candidate-limit status, and bounded next-page metadata. The UI labels ranked candidate totals and warns when a retrieval branch reaches its limit. Search history uses ranked-document wording.
- Added regression coverage for grouped duplicate chunks, capped candidates and pagination in keyword, semantic and hybrid modes, plus frontend summary tests. Backend tests: 146 passed using a temporary isolated Python environment; Ruff passed. Frontend lint and production build passed; the first frontend test run under concurrent load had two timeouts and was rerun with one worker. The build retains the large-bundle warning.
- Phase 1 live ingestion/reindex verification remains separately unconfirmed; these changes do not reindex documents or modify retrieval ranking.
# Audit remediation: Phase 3 RAG evaluation

- Added a synthetic eight-case RAG fixture, long-document corpus generator, observation scorer, and isolated-evaluation instructions. The scorer reports retrieval recall separately from fact-marker checks and manually reviewed claim/citation support; unmeasured rates remain null. It checks selected/mentioned context document IDs for leakage. No production documents, database records, or search indexes are modified by the scorer.
- Added tests that inspect selected and mentioned document passages in actual constructed provider prompts, exercise explicit cancellation of blocked generation, and validate scoring and safe fixture generation. Existing tests cover streaming interruption, retries, regeneration, citations, and scope filters.
- A flaky retry/regeneration test exposed equal timestamp ordering. New messages now receive timestamps strictly later than prior messages within a conversation; the regression test freezes the clock to reproduce this case. This remains subject to the existing single-process conversation lock.
- Verification: 152 backend tests passed in a temporary isolated Python environment; Ruff passed on changed files; frontend lint and production build passed. Three direct Ollama smoke checks using synthetic supplied excerpts answered one supported question, abstained on an unsupported question, and compared two excerpts with citations. These were not end-to-end retrieval tests and do not establish retrieval recall or hallucination rates. An earlier full test run exposed the timestamp issue; a subsequent run passed after the fix. Live end-to-end evaluation against an isolated fixture index remains outstanding.
# Spreadsheet column questions in chat

- The ordinary search for `warehouse`, `warehouse details`, and `warehouse derails` returned the inventory spreadsheet in the live library, but the stricter chat keyword query for the misspelled `warehouse derails` had no keyword hits. Semantic retrieval and generated answers were not reproduced for that historical turn.
- The spreadsheet row fallback now handles a short question whose non-generic terms match actual retrieved column names, including `warehouse details`. Returned rows must contain the requested fields; partial trailing lines from truncated excerpts are excluded. Ranking/calculation requests continue to be rejected by this fallback. The displayed sources remain the source documents of the quoted rows, with extractive rather than model-contribution percentages.
- Automated verification covers scoped and unscoped spreadsheet questions, source IDs, irrelevant columns, ranking requests, and truncated evidence. No existing conversations, indexes, or documents were changed; a backend restart and live retest are needed.
