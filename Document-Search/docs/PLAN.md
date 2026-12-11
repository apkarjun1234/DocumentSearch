# Implementation plan

Execute phases in order. Each phase builds on the preceding acceptance checks. Record results and blockers in [PROGRESS.md](PROGRESS.md).

The MVP covers document ingestion, hybrid search, and search history. AI chatbot features, RAG answer generation, and saved chat are outside the current scope.

## 1. Local foundation

- **Objective and scope.** Prove the Windows CPU development baseline and establish the project layout, service connections, configuration, health reporting, and migrations.
- **Dependencies.** Approved documentation and a Windows host with the prerequisites in [TECH_STACK.md](TECH_STACK.md).
- **Deliverables.** Frontend and API skeletons, uv and npm lockfiles, one-node OpenSearch Compose configuration, database migration setup, and setup notes.
- **Acceptance criteria.** The frontend reaches FastAPI. PostgreSQL migrations apply. OpenSearch, Docling, and CPU embeddings work together on the target host.
- **Verification.** Reproduce setup from a clean checkout. Apply migrations to an empty database, parse PDF and DOCX fixtures, generate a 768-dimensional embedding, and write and query a vector in OpenSearch. Record exact versions and resource observations.

## 2. Document library and ingestion

- **Objective and scope.** Build upload, manual recursive import, list, preview, download, deletion, processing status, retry, extraction, chunking, and indexing for supported formats (PDF, DOCX, TXT, XLSX, CSV, MD/Markdown, JSON, HTML/HTM, PPTX, XML, TSV).
- **Dependencies.** Phase 1 and a browser that supports native folder selection.
- **Deliverables.** Library UI and API, managed file storage, durable PostgreSQL jobs, extracted previews, and indexed chunks with source locators.
- **Acceptance criteria.** Supported fixtures reach Ready. Repeated folder imports skip duplicates. Malformed/empty/password-protected inputs fail with actionable messages. Failed documents expose a reason and can be retried. Deleted documents are excluded from subsequent retrieval and managed files are cleaned up.
- **Verification.** Upload and import PDF, DOCX, and TXT. Verify nested folders, cancellation, empty selection, and duplicate, corrupt, scanned, and unsafe relative-path cases. Preview and download each format. Interrupt indexing and restart, simulate a partial bulk failure and retry, then delete and verify cleanup.

## 3. Document processing and indexing

- **Objective and scope.** Reuse the Phase 2 ingestion pipeline and add configurable chunk sizing and overlap, stage visibility, and reindexing of existing documents.
- **Dependencies.** Phase 2, a healthy OpenSearch node, and the approved BGE model.
- **Deliverables.** Structured chunks with source locators, BGE embeddings, OpenSearch mappings, processing stages in the API and library, and a reindex command.
- **Acceptance criteria.** PDF, DOCX and UTF-8 TXT reach Ready with correctly located text and vectors. Existing files can be reindexed. Failed and interrupted work recovers safely and deletion removes indexed chunks.
- **Verification.** Test custom chunk settings, observe stage transitions, check indexed metadata and vectors for each format, and exercise reindex, retry, restart recovery, and deletion.

## 4. Hybrid Search and Search UI

- **Objective and scope.** Retrieve and display relevant indexed passages for natural-language queries.
- **Dependencies.** Phase 3 and a labeled fixture corpus.
- **Deliverables.** BM25 and cosine retrieval, Python RRF, search API, and results UI with excerpts and source locations.
- **Acceptance criteria.** Exact terms and paraphrases return expected evidence. Fusion is deterministic and results only reference active Ready documents.
- **Verification.** Assert known RRF rankings, run labeled keyword and paraphrase queries, open source previews, and exercise an empty corpus and an OpenSearch outage.

## 5. Search History Management

- **Objective and scope.** Keep a record of completed searches for the local user.
- **Dependencies.** Verified Phase 4 search.
- **Deliverables.** PostgreSQL search history, paginated and filtered API, recent searches, and controls to view, rerun, remove, or clear past queries.
- **Acceptance criteria.** History survives refresh. Rerunning an entry uses the current index. Removal and clearing persist.
- **Verification.** Run successful and failed searches, check idempotent retries and pagination, reload and restart, rerun an entry after changing the index, and verify filtering, individual removal, clearing, and search behavior when a history write fails. Record remaining browser and restart checks before completion.

## 6. Integration, Testing and Documentation

- **Objective and scope.** Verify the complete local workflow, regression coverage, and CPU resource use.
- **Dependencies.** Phases 1–5.
- **Deliverables.** Repeatable smoke checklist, benchmark observations, updated README, and completion evidence in the progress log.
- **Acceptance criteria.** A clean Windows setup completes the workflows across all three formats. Failures surface clearly, recovery works, and earlier phase checks still pass.
- **Verification.** Run backend, frontend, and integration checks. Walk through upload and folder import, preview and download, hybrid search, search history, restart recovery, and deletion. Record timings, peak memory, disk usage, and remaining limitations.
