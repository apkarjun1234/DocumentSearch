# Project progress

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

For each phase, add the date, environment and versions, checks run, results, and unresolved blockers. Mark a phase complete after its [acceptance criteria](PLAN.md) pass.
