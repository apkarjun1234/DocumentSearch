# Project Analysis

## 1. Project Overview

- **Purpose/domain:** Local, single-user intelligent document search for an English-language personal document collection (`docs/PROJECT.md:3-4`, `README.md:3-5`).
- **What it does:** Users upload/import PDF/DOCX/UTF-8 TXT files, the backend stores originals/previews, extracts/chunks/embeds/indexes content in OpenSearch, and users search by keyword/semantic/hybrid mode with ranked passage results (`backend/app/documents/routes.py:90-207`, `backend/app/documents/processing.py:86-245`, `backend/app/search/routes.py:116-271`, `frontend/src/features/documents/DocumentLibrary.tsx:152-361`, `frontend/src/features/search/SearchPage.tsx:35-99`).
- **Target users/roles:** Single local user; no authentication/RBAC (`docs/PROJECT.md:24`, `docs/ARCHITECTURE.md:3`).
- **Major workflows:** upload/import -> queued processing -> extract/chunk/embed/index -> preview/download/retry/delete; search by mode with pagination and preview/download from results; service status check (`docs/PROJECT.md:7-13`, `frontend/src/App.tsx:13-33`).
- **Current status:** MVP in-progress. Docs/progress mark Phases 1-3 complete, Phase 4 in progress (search implemented but verification gaps remain), Phase 5-6 planned. Search history is not implemented (`docs/PROGRESS.md:5-12`, `docs/PROGRESS.md:122-134`, `README.md:3`, `README.md:155-161`).

## 2. Technology Stack

| Area | Evidence | Version / dependency | Why used |
|---|---|---|---|
| Frontend | `frontend/package.json` | React 19.1, MUI 7.3 + Emotion, Vite 7, TypeScript ~5.9, ESLint 9, Node `>=22.12 <23` | SPA UI, component system, fast local dev/build, typed client code. |
| Backend | `backend/pyproject.toml` | Python `>=3.12,<3.13`, FastAPI 0.115+, uvicorn, Pydantic settings | Local HTTP API, typed settings, simple runtime. |
| Data/storage | `backend/pyproject.toml`, `compose.yaml`, `backend/app/db.py` | PostgreSQL (host), SQLAlchemy 2.0, psycopg3, Alembic; local filesystem | Durable metadata/jobs; managed originals/previews; migrations. |
| Search/index | `compose.yaml`, `backend/app/documents/index.py`, `backend/app/search/routes.py` | OpenSearch 3.3.2 (Compose), opensearch-py 3, BM25 + Lucene k-NN cosine + Python RRF | Single index supports lexical+vector retrieval and deterministic fusion. |
| Extraction/embeddings | `backend/pyproject.toml`, `backend/app/documents/processing.py`, `backend/app/documents/chunks.py` | Docling 2.157+, Sentence Transformers 6.3+, CPU PyTorch/torchvision (PyTorch CPU index) | Local PDF/DOCX parsing and 768-dim BGE embeddings; no paid API. |
| Tests/quality | `backend/pyproject.toml`, `frontend/package.json` | pytest/httpx, Ruff (E,F,I), ESLint, TS typecheck, Vite build | Automated checks for backend/frontend. |

- **Version/dependency notes:** `backend/uv.lock` and `frontend/package-lock.json` exist (lockfiles committed). Runtime pins are mostly ranges; OpenSearch image is pinned (`compose.yaml:4`). BGE model is pinned by revision in code (`backend/app/documents/chunks.py:15-18`).
- **Outdated/deprecated/redundant:** No obviously deprecated runtime deps from source inspection. Potential maintenance risk: broad ranges (`>=`), duplicate frontend lint commands (`tsc` in both lint/build scripts is redundant but harmless), and `frontend/dist`, `backend/.venv`, `backend/__pycache__`, `data/` artifacts exist in workspace though mostly gitignored (`.gitignore:1-10`).
- **Not needed / scope drift:** `torchvision` is declared (`backend/pyproject.toml:15`) but no source reference found; likely unnecessary for text embeddings/parsing. `data/semantic-*`/phase4 JSON files exist outside documented fixtures; useful for analysis but not product runtime.

## 3. Project Architecture

- **Structure/patterns:** Monorepo with `frontend/` (feature-oriented React), `backend/app/` (FastAPI + domain modules), `backend/alembic/` migrations, `backend/tests/`, `docs/`, `tests/fixtures/` (`README`, tree). Backend uses thin route handlers + module services (`documents/routes.py`, `documents/processing.py`, `documents/index.py`, `search/routes.py`). Frontend uses feature folders (`features/documents`, `features/search`, `features/health`) and shared components.
- **Module responsibilities:**
  - `backend/app/main.py`: app lifecycle, health/readiness, worker thread startup, global DB exception handler.
  - `backend/app/config.py`: env settings/validation.
  - `backend/app/db.py`: SQLAlchemy engine/base.
  - `backend/app/documents/*`: model, storage/validation, extraction/chunking/indexing, HTTP routes, reindex command.
  - `backend/app/search/routes.py`: search API, BM25/kNN/RRF, result shaping.
  - `frontend/src/App.tsx`: tabbed shell. `DocumentLibrary.tsx`: upload/import/list/preview/download/retry/delete. `SearchPage.tsx`: search UI. `ServiceStatus.tsx`: health UI.
- **Data flow:** Browser -> Vite proxy `/api` (`frontend/vite.config.ts:10-16`) -> FastAPI `/api/v1/*`. Upload/import posts multipart to `/documents` (`api.ts:39-45`, `directoryImport.ts:21-45`), stored as managed temp+final file with hash dedupe (`storage.py:79-106`, `routes.py:54-117`). Worker polls Postgres queue, extracts (Docling/TXT), chunks with BGE tokenizer, embeds with SentenceTransformer, bulk-indexes into OpenSearch, marks ready/failed (`processing.py:86-245`, `chunks.py:90-186`, `index.py:92-193`). Search embeds query (semantic/hybrid), queries OpenSearch with Ready-ID filter, fuses via RRF in Python, rechecks Ready docs in Postgres, returns grouped chunks (`search/routes.py:116-271`).
- **State management:** Frontend local React state/hooks only; no global store. Polling refreshes documents while processing (`DocumentLibrary.tsx:62-114`). Snackbar via context (`components/snackbar/*`).
- **DB interactions:** PostgreSQL stores documents + processing state/flags; transactional claim/update patterns (`processing.py:103-139`, `routes.py:68-76`, `200-229`). Alembic migrations 0001-0006 track schema (`backend/alembic/versions/*`).
- **Evaluation:** Separation is generally good for MVP size. Boundaries are pragmatic but coupled in places (search logic inside route module; worker does orchestration+state+index+filesystem). Scalability is limited by single-process in-thread worker, in-memory model load per process behavior, and no background job infrastructure beyond DB rows.

## 4. Features and Functionalities

| Feature | Status | Implementation evidence | Notes |
|---|---|---|---|
| Upload PDF/DOCX/TXT | Completed (code+recorded verification) | `POST /documents` (`routes.py:90-117`), UI upload (`DocumentLibrary.tsx:166-190`) | Sequential uploads; size/type/header/zip checks (`storage.py:35-106`). |
| Folder import from browser | Completed | `directoryImport.ts`, folder input (`DocumentLibrary.tsx:190-203`) | Client-side traversal via `webkitdirectory`; skips unsupported/duplicates/empty. |
| List/status/error display | Completed | `GET /documents` (`routes.py:120-129`), table/status chips (`DocumentLibrary.tsx:255-337`) | Shows stage labels and failure reason. |
| Retry failed document | Completed | `POST /documents/{id}/retry` (`routes.py:220-233`) | Only failed docs retryable. |
| Preview/download | Completed | `/preview`, `/download` (`routes.py:137-182`) | PDF inline; DOCX/TXT preview uses extracted text. |
| Delete managed doc | Completed (async cleanup) | `DELETE` marks deleting (`routes.py:200-208`), worker cleanup (`processing.py:140-157`) | Immediate hide; eventual file/index/row cleanup with retry. |
| Extraction/chunking/indexing pipeline | Completed | `processing.py`, `chunks.py`, `index.py` | Deterministic chunk IDs; batch embeddings; OpenSearch bulk checks. |
| Reindex existing ready docs | Completed | `documents/reindex.py`, README instructions | Queues ready docs; worker replaces chunks. |
| Search (keyword/semantic/hybrid) | Partially verified | `search/routes.py`, `SearchPage.tsx` | Implemented and unit-tested for helpers; live/browser/large-corpus verification incomplete (`SEARCH_VERIFICATION.md`, `PROGRESS.md:122-134`). |
| Search history (view/rerun/remove/clear) | Missing | No backend/frontend/history model/routes found | Planned Phase 5. |
| Auth/RBAC/OCR/cloud/chat/RAG | Not implemented (out of MVP) | Docs confirm out of scope (`docs/PROJECT.md:24`) | OCR explicitly disabled (`processing.py:44-57`). |

- **Mock/hardcoded/placeholders:** No mock data in runtime path. Hardcoded defaults exist by design (ports, index name, limits, model id/revision) (`config.py:18-33`, `chunks.py:15-21`). `data/` contains local artifacts from prior runs (not source fixtures).

## 5. Code Quality

- **Positives:** Clear typed schemas/models (`model.py`, Pydantic response models), consistent API error shape (`http.py:error`), small focused modules, safe-ish file handling (generated IDs, traversal checks, temp-file staging), idempotent-ish cleanup/retry behavior (`storage.py`, `processing.py`).
- **Standards/patterns:** Python type hints used broadly; Ruff rules limited to E/F/I (`pyproject.toml:34-35`). Frontend strict TS (`tsconfig.json:9-11`) and function components.
- **Issues / smells:**
  - Duplicate preview-dialog logic was removed (shared component exists) but search/library still duplicate some formatting/state patterns (minor).
  - `SearchPage` highlight splits by regex built from user terms without limiting term count/size edge cases; low risk but unbounded pattern complexity (`frontend/src/features/search/SearchPage.tsx:13-20`).
  - `documents/index.py` mapping validation is manual and brittle to additive compatible fields (`index.py:65-99`).
  - `processing.py` swallows broad exceptions and converts to generic failures (good for UX, weaker for observability) (`processing.py:197-239`).
  - No structured logging/config for request IDs; logging is basic.
  - Backend lint scope is narrow (no mypy, no bandit/ruff security rules, no formatting enforcement shown).
- **Type safety/error handling/validation:** Good at boundaries (Pydantic settings/request validation, upload/path/size/content checks, DB constraint). Frontend uses TS types but API responses are trusted without runtime schema validation.
- **Readability:** Generally readable and small functions; some long functions (`processing.py:process_one`, `search/routes.py:search`) would benefit from extraction.

## 6. Bugs and Issues

Classification: **Confirmed** = evidenced by code/tests/docs; **Potential** = likely/risky but not reproduced live in this session.

| Priority | Type | File:line | Issue | Root cause / evidence | Impact | Recommendation |
|---|---|---|---|---|---|---|
| High | Confirmed limitation / product bug-risk | `backend/app/search/routes.py:150-159` | Search hard-fails when Ready docs > 65,536. | Explicit guard raises `search_capacity`; OpenSearch terms default limit noted in comment. | MVP can become unusable on larger local libraries. | Use search-after/scrolling strategy, chunked filters, or indexed "ready" flag in OpenSearch; add capacity test. |
| High | Confirmed relevance issue | `backend/app/search/routes.py:171-236`, `docs/SEARCH_VERIFICATION.md:33-45` | Semantic search returns nearest neighbors for unrelated queries; hybrid preserves keyword false positives. | kNN always returns neighbors unless filtered by score; keyword BM25 matches common terms; verification shows negative-query failures. | Low trust/noisy results ("search returns irrelevant docs"). | Add minimum relevance/score gating strategy per mode, UI "no confident match" state, better ranking calibration, and evaluation corpus. |
| Medium | Confirmed architectural limitation | `backend/app/main.py:66-85` | Single in-process worker thread, started in web process. | Worker launched in FastAPI lifespan; no supervisor/lease/heartbeat. | Worker crash/stall couples to API process; limited throughput; no horizontal scaling. | Keep for MVP but add health signal for worker, heartbeat timestamps, and optional separate worker command. |
| Medium | Potential data consistency/perf | `backend/app/search/routes.py:140-149`, `171-195` | Search loads all Ready IDs into memory and sends terms filter each request. | `select(Document.id)...` then large `terms` filter. | Memory/latency growth with library size; pressure before 65k cap. | Paginate IDs / cache eligible set briefly / denormalize readiness into index with guarded sync. |
| Medium | Potential correctness gap | `backend/app/documents/index.py:65-99` | Index mapping compatibility check is partial/manual. | Hand-rolled property/method comparison; does not fully validate all mapping/settings compatibility. | Possible false reject/accept on mapping changes; harder upgrades. | Compare canonicalized mapping subset or versioned index migration strategy with explicit rebuild. |
| Medium | Potential security/ops | `backend/app/main.py:95-107` | DB exception handler returns generic 503 but logs only warning without context. | Broad SQLAlchemy handler. | Harder diagnosis; users see opaque outages. | Log exception type/correlation id; keep safe client message. |
| Medium | Potential UX bug | `frontend/src/features/search/SearchPage.tsx:56-63` | Search errors clear results but keep prior `submitted` query; pagination condition uses `submitted`/`response`. | State reset only for response. | Minor stale UI state after failure. | Clear `submitted` on error or gate rendering by both. |
| Low | Confirmed maintainability issue | `backend/pyproject.toml:15` | `torchvision` dependency appears unused. | No references in `backend/app`. | Larger install/runtime surface. | Remove if not required by Docling runtime; verify lock/install. |
| Low | Potential runtime issue | `backend/app/documents/processing.py:175-196` | Preview text is rewritten only for non-PDF and only on successful extraction path before indexing; failed extraction may leave stale preview file from previous ready state only in unusual manual states. | Preview replacement occurs before indexing and not on failed reindex. | Stale preview unlikely due status guards but possible in inconsistent storage states. | On failure/retry path, consider removing stale preview when source invalid/missing. |
| Low | Confirmed test gap | `backend/tests/*`, frontend no tests | No tests for search route integration, worker lifecycle, deletion race conditions, or frontend components. | Only 4 backend test files; no frontend test runner config. | Regression risk in Phase 4+ flows. | Add API integration tests with fake OpenSearch/Postgres fixtures and UI tests for key flows. |

No confirmed crashes were reproduced in this session; runtime checks were not executed here.

## 7. Performance Analysis

- **Potential bottlenecks:**
  - Model load/embedding cost: first semantic/hybrid request can be very slow (recorded 9.9s/173s cold in docs) (`docs/SEARCH_VERIFICATION.md:47`, `docs/PROGRESS.md:130-132`).
  - In-process worker does extraction+embedding+indexing sequentially per job (`processing.py:86-245`).
  - `index.replace` builds vectors and bulk indexes in batches of 16; full refresh after indexing (`index.py:118-193`).
  - Search fetches all Ready IDs from Postgres and passes as terms filter (`search/routes.py:140-159`).
  - Frontend bundles MUI app as single chunk; Vite build previously warned about bundle size (`docs/PROGRESS.md:125-132`).
- **Rendering/API/resource notes:** Document list polls every 1.5s while processing (`DocumentLibrary.tsx:99-114`)—acceptable for single user, but noisy. Search endpoint computes embedding synchronously in request thread.
- **Recommendations:** preload model optionally behind config; add worker/search timeouts/metrics; lazy-load Search/Status tabs; paginate or virtualize document table for large libraries; cache Ready-ID set for short TTL; consider background warmup and index readiness flag denormalization.

## 8. Security Analysis

- **Auth/authorization:** None (by design, local single-user MVP). All endpoints are open on loopback-intended deployment (`docs/PROJECT.md:24`).
- **Positive controls:** Loopback host + same-origin checks for document routes (`documents/http.py:30-57`); upload size enforcement by content-length and streamed bytes (`http.py:46-76`); filename/path validation and generated storage names (`storage.py:35-77`); SQLAlchemy parameterization/ORM usage; DB connect timeout/statement timeout (`db.py:11-15`).
- **Risks:**
  - **CORS/origin model is partial:** checks only on document router, not globally on search/health routes (`search/routes.py` has no `DocumentRoute`). Low in local loopback context, but inconsistent.
  - **No CSRF/auth tokens:** acceptable only for trusted local single-user loopback.
  - **Denial of service/resource exhaustion:** expensive semantic queries/model load can block request threads; large uploads/import loops are sequential but still can consume CPU/disk.
  - **Dependency/model supply chain:** runtime downloads model assets on first run (`README` notes), Docker image pinned but Python/npm deps mostly ranged.
  - **Sensitive data handling:** `.env` exists locally (contains DB credentials in workspace context) and is gitignored; no secrets printed by code. Report avoids exposing values.
  - **File parsing:** Docling/zip/pdf parsing are external libraries; malformed files are handled, but parser vulnerabilities depend on upstream versions.
- **Common checks:** No command injection/path traversal observed in managed storage paths; SQL injection not evident. Missing security headers are mostly irrelevant for local API except preview/download uses `X-Content-Type-Options` (`routes.py:153-182`).

## 9. Feature Suggestions

| Suggestion | Value | Complexity | Priority | Notes |
|---|---|---:|---|---|
| Complete Phase 4 verification/fixes (relevance threshold UX, stale-index handling) | High | Medium | P0 | Required for MVP credibility. |
| Implement Phase 5 search history (Postgres table + CRUD/rerun) | High | Medium | P1 | Explicit MVP requirement. |
| Add search filters (format/status/date) and "no confident match" messaging | Medium | Low-Med | P1 | Improves usability without overengineering. |
| Add background worker health/heartbeat indicator | Medium | Low | P1 | Operational visibility for single-process design. |
| Add integration/e2e smoke tests (upload->ready->search->delete) | High | Medium | P1 | Protects regressions. |
| Optional: cancel/requeue stuck jobs, document reprocess action for ready docs | Medium | Medium | P2 | Useful for maintenance; keep simple. |
| Avoid: auth/multi-user/OCR/cloud connectors/chat RAG now | Low for MVP | High | Defer | Out of scope per requirements. |

## 10. Implementation Roadmap

### Phase A — Stabilize Search (P0)
- **Fix/complete:** relevance behavior and verification gaps; empty/confident-result UX.
- **Modules:** `backend/app/search/routes.py`, `backend/tests/test_search.py` (+new integration tests), `frontend/src/features/search/SearchPage.tsx`, `docs/SEARCH_VERIFICATION.md`.
- **Approach:** add mode-specific min-score/labeling rules, explicit "low confidence" handling, tests for negative queries and stale chunks; run browser smoke.
- **Deps:** existing indexed corpus/fixtures.
- **Benefit:** trustworthy Phase 4.
- **Complexity:** Medium.
- **Risks:** over-filtering recall.

### Phase B — Search History (P1)
- **Modules:** new Alembic migration + model/table, `backend/app/search` or `history` routes/service, frontend Search/History UI.
- **Approach:** store query/mode/timestamp/result count; endpoints list/rerun/delete/clear; rerun calls normal search.
- **Deps:** Phase A stable search response.
- **Benefit:** completes MVP workflow.
- **Complexity:** Medium.
- **Risks:** schema migration/order; UI clutter.

### Phase C — Hardening & QA (P1)
- **Modules:** `backend/app/main.py`, `documents/processing.py`, tests, docs.
- **Approach:** worker heartbeat/status, better logs, remove unused deps, add integration tests and Windows smoke script.
- **Deps:** Phases A-B.
- **Benefit:** production-readiness for local MVP.
- **Complexity:** Medium.
- **Risks:** minor behavior changes around startup/status.

### Phase D — Integration/Docs/Release evidence (P2)
- **Modules:** `docs/PROGRESS.md`, `README.md`, `docs/SEARCH_VERIFICATION.md`.
- **Approach:** run full acceptance matrix (upload/import/search/history/restart/delete), record timings/resources.
- **Benefit:** auditable completion.
- **Complexity:** Low-Med.

## 11. Project Evaluation

| Category | Rating (/10) | Reasoning |
|---|---:|---|
| Architecture | 7.5 | Clear modular monorepo and pragmatic local design; some coupling and single-process worker/search scaling limits. |
| Code quality | 7.0 | Typed, readable, generally defensive; limited tests/lint depth and some long functions. |
| Functionality | 6.8 | Core library/ingestion strong; search implemented but not fully verified; history missing. |
| Performance | 6.0 | Works for small local sets; cold model load and scaling/query strategies are weak spots. |
| Security | 6.5 | Good local-boundary/file validation basics; no auth by design and inconsistent route protections. |
| Scalability | 5.5 | Single-node/single-worker/65k search cap/in-memory Ready ID filter constrain growth. |
| Maintainability | 7.0 | Docs and structure are strong; more automated integration coverage needed. |
| UI/UX | 7.2 | Simple MUI workflow, statuses/previews/snackbars; search confidence/history/empty states can improve. |
| Production readiness | 5.8 | Good local MVP foundation, but incomplete MVP scope (history) and unresolved search verification/relevance gaps. |

## 12. Final Analysis Report

### Executive summary
The project is a well-documented local Windows-first document-search MVP with a functioning document library/ingestion pipeline and an in-progress hybrid search feature. Core architecture matches the documented plan (FastAPI + PostgreSQL + OpenSearch + local BGE/Docling). Main gaps are Phase 4 verification/relevance quality and missing Phase 5 search history.

### Technology stack
React 19 + MUI + Vite + TS frontend; Python 3.12 FastAPI backend; PostgreSQL + SQLAlchemy/Alembic; OpenSearch 3.3.2; Docling + SentenceTransformers (`BAAI/bge-base-en-v1.5`, rev pinned) + CPU torch; Ruff/pytest/ESLint/TS build.

### Architecture overview
Browser SPA -> FastAPI `/api/v1` -> PostgreSQL metadata/jobs + managed filesystem + OpenSearch chunk index. In-process worker handles extraction/chunking/embedding/indexing and deletion cleanup. Search combines BM25 and kNN with Python RRF and Ready-doc DB recheck.

### Existing features and implementation status
Implemented: upload/import/list/preview/download/delete/retry, processing stages, reindex, keyword/semantic/hybrid search UI+API. Partial: Phase 4 verification/relevance. Missing: search history. Out-of-scope: auth/RBAC/OCR/chat/RAG/cloud.

### Identified bugs and issues
Highest-impact confirmed issues: 65,536 Ready-ID search cap; semantic/hybrid irrelevant results for unrelated queries (per recorded verification); incomplete automated/browser verification. No live runtime failures reproduced in this session.

### Security and performance concerns
Security is acceptable for local single-user loopback but lacks auth and has inconsistent route-level host/origin enforcement. Performance risks include cold model load, synchronous embedding in requests, and scaling limits around worker and Ready-ID filtering.

### Recommended improvements
Finish Phase 4 relevance/verification, add history, add integration tests, add worker heartbeat/observability, and remove unused dependency (`torchvision`) after confirmation.

### Suggested new features
Only MVP-aligned: search history, low-confidence/no-result guidance, small filters, reprocess controls. Defer non-MVP features.

### Prioritized implementation roadmap
P0 stabilize/verify search; P1 implement history + hardening/tests; P2 full integration/perf documentation.

### Overall project rating
**6.8 / 10** (good local MVP foundation; not fully complete/verified).

### Production readiness assessment
**Not production-ready (and MVP not fully complete).** Suitable as a local development prototype after environment setup, with Phase 4 verification gaps and Phase 5 missing. Use only in trusted local single-user context.

## Evidence and limitations

- Evidence sources: actual source files under `backend/app`, `frontend/src`, migrations, tests, config files, and project docs (`docs/*`, `README.md`).
- This session did not start Docker/Postgres/FastAPI/Vite, did not execute tests/builds, and did not query live DB/OpenSearch indexes. Verification claims above cite recorded results in `docs/PROGRESS.md` and `docs/SEARCH_VERIFICATION.md`.
- Workspace contains local artifacts (`backend/.venv`, `frontend/node_modules`, `frontend/dist`, `data/`, `.env`); analysis avoided exposing secrets and did not modify source code.
