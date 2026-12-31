# DocuVault technical audit

## 1. Executive summary

DocuVault has a coherent foundation for its stated purpose: a **local, single-user document search application**. The frontend, FastAPI backend, PostgreSQL metadata, managed document storage, OpenSearch index, and Ollama integration have identifiable responsibilities. The implementation includes safeguards such as upload limits, generated storage filenames, database-backed processing states, search eligibility checks, scoped chat retrieval, and source snapshots.

The most important finding is a **document indexing completeness defect**: several text and structured-file extractors limit the text returned for indexing, yet the document can still become Ready. Search and AI chat can therefore miss information that exists later in a document.

Other significant concerns:

- A missing OpenSearch index is reported as an empty search result, which can conceal an index-loss or configuration problem.
- Source attribution uses lexical evidence matching. It is an estimate, not proof that a claim is true or an objective measurement of model reliance.
- Worker recovery, temporary-file cleanup, chat locks, and generation limits assume one application process. They are unsafe as a basis for scaling to multiple workers.
- There is no authentication, user isolation, or tamper-resistant audit trail. This fits the local single-user scope but prevents a safe shared deployment.
- OCR exists in the inspected source, but the OCR tests mock the converter. Actual OCR quality and model availability were **not verified**.

**Readiness assessment:** suitable for further local testing with non-critical documents; not yet demonstrably ready for production use where completeness, recovery, or security matters. It is not ready for a multi-user deployment.

The review is based on source inspection and the checks in Section 10. It is not a penetration test, load test, visual accessibility assessment, or live end-to-end validation.

## 2. Technology and architecture inventory

| Area | Actual implementation |
|---|---|
| Frontend | React with TypeScript, MUI, Vite, React Markdown and Vitest. Installed versions reported by `npm list` include React **19.3.1**, MUI **7.3.11**, TypeScript **5.9.3**, Vite **7.3.8**, and Vitest **3.2.7**. |
| Backend | FastAPI, SQLAlchemy, Pydantic, Alembic and Uvicorn. `backend/uv.lock` records FastAPI **0.166.0**, Docling **2.157.0**, OpenSearch Python client **3.2.0**, and ONNX Runtime **1.32.0**. The project specifies Python **3.12**. |
| Database | PostgreSQL for documents, search history, conversations, message/source snapshots, and audit events. SQLite is used in some tests. |
| File storage | Managed originals and extracted previews on the local filesystem, with UUID-based names. |
| Extraction | Docling for PDF, image, DOCX and PPTX paths; native or library extractors for text and structured formats. OCR is configured through RapidOCR. |
| Embeddings | `BAAI/bge-base-en-v1.5`, pinned revision, 768 dimensions, CPU execution. See `backend/app/documents/chunks.py:15`. |
| Search | OpenSearch **3.3.2** in Compose. BM25 and vector k-NN are combined with reciprocal rank fusion; optional cross-encoder reranking exists. |
| Chat | Local Ollama provider; default configured model is `qwen2.5:3b`. Responses use SSE progress and buffered, evidence-checked output. |
| Audit | Database-backed activity records with an in-memory, bounded, best-effort write queue and CSV export. |
| Deployment | OpenSearch Compose service plus host-run PostgreSQL, FastAPI and Vite. A complete production deployment stack was not found. |

**Data flow:** browser → FastAPI → managed files and PostgreSQL → ingestion worker → extraction/chunking/embeddings → OpenSearch. Search and chat obtain eligible Ready document IDs from PostgreSQL, query OpenSearch, and recheck results against PostgreSQL. Chat sends selected passages to Ollama, evaluates generated claims against passages, and stores message/source snapshots.

## 3. Feature implementation status

“Complete” means a feature has an implemented path, not that it was verified live or is production-certified.

| Feature | Status | Findings | Recommendation |
|---|---|---|---|
| Single and multiple uploads | Partial | Multipart upload, size/type validation, duplicate detection and multi-file UI exist. End-to-end behavior was not run during this audit. | Add live regression coverage and clearer ingestion-completeness status. |
| Directory import | Partial | Browser enumerates files and uploads through the normal API; import summary is browser-reported. | Test interruption, large folders and recovery. |
| Document listing and filters | Complete | Paged API, filtering and infinite-scroll UI exist. | Address hidden selections after filtering; see DV-03. |
| Preview and download | Partial | PDF preview and extracted-text preview exist; original and selected-file ZIP downloads exist. Image preview is extracted text rather than an original-image viewer. | Add explicit preview-type messaging and test missing files. |
| Delete and cleanup | Partial | Deletion marks the record and worker removes index entries and files. Bulk deletion uses individual requests. | Test crash/restart and cross-store failures. |
| Metadata, tags and versions | Partial | Filename, format, size, dates and relative path are stored. General metadata editing, tags and versioning were not found. | Prioritize metadata if users need it. |
| Duplicate detection | Complete | SHA-256 uniqueness is used for uploads. | Document that identical files under different names are skipped. |
| Processing status and retry | Partial | Queued, processing, failed and Ready states, stages and retry exist. Ready does not guarantee complete indexing. | Fix DV-01 and add completeness information. |
| PDF/DOCX/PPTX and image extraction | Partial | Docling path exists; OCR is enabled for PDF/images. | Run real OCR integration tests with representative files. |
| TXT and structured formats | Partial | TXT, Markdown, CSV, TSV, XLSX, JSON, HTML and XML extractors exist. Limits affect indexed content. | Fix DV-01 and explicitly surface remaining bounds. |
| Reindex | Partial | CLI queues Ready documents for reprocessing. No dedicated administrative UI was found. | Document and test recovery/reindex procedure. |
| Keyword, semantic and hybrid search | Partial | All three modes exist; hybrid uses RRF and optional reranking. | Fix missing-index signaling and evaluate relevance against a representative corpus. |
| Search filters/history | Complete | Format/date filters and persisted, deduplicated search history exist. | Validate query plans as data grows. |
| Search pagination | Partial | UI pagination/infinite loading exists, but results are limited by a bounded candidate set. | Communicate bounded totals and assess retrieval for large corpora. |
| Conversations and history | Partial | Create, list, rename, delete, paged history and persisted messages exist. | Validate migrations and recovery with PostgreSQL. |
| Chat retrieval and document scope | Partial | Ready-document retrieval, multiple selected documents and mentions are implemented. | Expand regression evaluation across documents and questions. |
| Citations and percentages | Partial | Per-message sources, snippets, page metadata where available, and estimated shares are implemented. | Treat attribution as an estimate; evaluate false matches and omissions. |
| Chat streaming, retry and stop | Partial | SSE, cancellation, retry and regenerate paths exist. Answer text is buffered until validation; progress events stream. | Test disconnects, cancellation and concurrent requests end to end. |
| Audit Activity | Partial | Capture, filtering, pagination, summary and CSV export exist. Writes are best effort; browser reports directory summaries. | Do not use as a compliance audit without a stronger design. |
| Dashboard | Partial | Database-derived counts, document metrics and recent activity are implemented. | Benchmark aggregate queries; verify values against real operations. |
| Authentication and authorization | Missing by design | No user authentication, roles or document ownership boundary was found. | Required before shared or remotely accessible deployment. |
| Backup and restore | Not verified | No complete, tested application-level backup/restore workflow was found in the inspected implementation. | Add and exercise a coordinated recovery procedure. |

## 4. Confirmed bugs and issues

These findings follow directly from the code paths. Their operational impact should still be validated against representative data.

| ID | Severity | Module and evidence | Issue and realistic scenario | Recommended fix |
|---|---|---|---|---|
| **DV-01** | High | `backend/app/documents/extraction.py:15`, `backend/app/documents/processing.py:192` | **Preview limits also limit indexed content.** Text/structured extractors return at most 300,000 characters; XLSX also stops after 2,000 rows and 80 columns. Returned text is passed into chunking, and successful processing marks the document Ready. A fact in row 2,001 may never be searchable despite the file appearing Ready. JSON/XML node limits likewise restrict content. | Separate preview generation from full indexing. Stream or batch complete content, or explicitly reject/mark partially indexed documents and show users the limit. Add boundary tests and reindex affected files after a fix. |
| **DV-02** | High | `backend/app/search/routes.py:498` | **Missing index is presented as zero results.** If PostgreSQL contains Ready documents but the configured OpenSearch index is missing, search returns an empty successful response. Users can conclude no matching content exists when the index needs recovery. | Distinguish an empty library from a missing index with eligible documents. Return actionable unavailable/reindex status and surface it in health and UI. |
| **DV-03** | Medium | `frontend/src/features/documents/DocumentLibrary.tsx:70`, `:449` | **Selected documents can remain hidden after filtering.** Selection is retained while the result list changes. If a filter returns no documents, the header checkbox is not rendered, but the selected-action toolbar remains. Users can act on files no longer visible and cannot clear selection from that empty view. | Make the selected scope visible and always clearable, or reset selection explicitly when filters change. Add a regression test. |
| **DV-04** | Medium | `backend/app/documents/storage.py:104`, `backend/app/documents/extraction.py:254` | **XML is parsed before the hardened DTD/entity check.** Upload validation calls the standard-library parser; later extraction rejects DTD/entity declarations and uses `defusedxml`. Exploitability or resource impact was not tested. | Apply the hardened parser and DTD/entity rejection at the upload boundary before parsing. Add adversarial XML tests. |
| **DV-05** | Medium | `backend/app/search/routes.py:442`, `:648` | **Search totals are candidate-set totals, not exhaustive corpus totals.** Each search collects a bounded number of chunks, groups them into documents and paginates. For common terms, later matching documents may not appear, while `total` reports only grouped candidates. | Label totals as bounded results or implement search supporting the intended completeness and pagination semantics. |
| **DV-06** | Medium | `frontend/src/features/documents/DocumentLibrary.tsx:232`, `backend/app/documents/routes.py:535` | **Large selected downloads can consume substantial resources.** The server constructs the complete ZIP, spilling to disk after 8 MB, and the browser reads the full response into a Blob. Large selections can exhaust temporary storage or browser memory. | Set and communicate a bundle-size limit, provide progress/failure feedback, and avoid buffering the entire archive in browser memory where feasible. |
| **DV-07** | Low | `README.md:52`, `backend/app/config.py:37`, `backend/app/documents/processing.py:52` | **Documentation contradicts current configuration.** README says OCR is disabled and describes a different default Ollama model, while code enables OCR and defaults to `qwen2.5:3b`. | Update documentation after validating OCR and deployment configuration. |

All items can affect existing behavior: DV-01, DV-02 and DV-05 directly affect search/chat results; DV-03 and DV-06 affect document operations; DV-04 affects upload handling; DV-07 affects configuration and support.

## 5. Security findings

| ID | Classification | Severity | Finding and impact | Remediation |
|---|---|---|---|---|
| **SEC-01** | Confirmed architectural limitation | High for shared deployment; informational for intended trusted local use | No authentication, authorization, or document ownership boundary was found. A process or person able to access the local service can use document APIs. Host/Origin checks are not user authentication. | Keep services on trusted loopback locally. Before shared deployment, add identity, authorization and per-document access checks across API, search and chat. |
| **SEC-02** | Confirmed configuration risk | High if exposed outside the trusted host | `compose.yaml:3` disables OpenSearch security. Its published port is bound to loopback, reducing remote exposure, but local processes can reach it. | Do not expose this configuration on a network. For shared deployment, enable authenticated, encrypted service access and network isolation. |
| **SEC-03** | Potential risk | Medium | DV-04: XML parsing occurs before the later hardened check. No exploit was attempted. | Harden validation at the first parsing boundary and test resource limits. |
| **SEC-04** | Confirmed limitation | Medium | `backend/app/audit/service.py:12` uses a bounded in-memory queue and logs dropped or failed writes. A crash or queue saturation can lose events. No application API to edit audit records was found, but no database-level tamper-proof mechanism was established. | Describe it as activity history, not a compliance/security audit. For stronger requirements, use durable delivery, restricted database permissions and monitoring. |
| **SEC-05** | Confirmed limitation | Medium | `backend/app/audit/routes.py:115` accepts a browser-reported import summary. It cannot independently prove reported counts. | Label browser-reported events, or derive summaries from server-side operation records. |
| **SEC-06** | Potential risk | Medium | Documents are untrusted input to an LLM. Prompt instructions cannot guarantee resistance to prompt injection. | Add adversarial evaluations; avoid privileged model tools; keep authorization outside the model. |
| **SEC-07** | Improvement opportunity | Low | Inspected SQL queries use SQLAlchemy parameters; previews use `nosniff`, and CSV export protects formula-leading values. These are positive controls, not a complete security assessment. | Add automated security tests and dependency review; verify production headers and boundaries. |

No actual credentials are included in this report. No exploitation, credential testing, or network exposure testing was performed.

## 6. Performance and scalability

These are code-based expectations, not benchmark results.

| Scenario | Observed boundary or risk | Practical next step |
|---|---|---|
| **1,000 documents** | Search loads eligible Ready IDs from PostgreSQL and includes them in OpenSearch filters on each request. This may be acceptable locally, but has not been benchmarked. | Measure p50/p95 latency, memory, indexing throughput and result quality with realistic files. |
| **10,000 documents** | Eligibility-list construction and request payload size grow with the corpus; bounded candidate retrieval can omit documents for broad queries. Dashboard folder calculation also iterates relative paths. | Profile queries and payloads; consider index metadata/filter design and aggregation improvements if measurements justify them. |
| **100,000 documents** | `backend/app/search/routes.py:479` explicitly rejects searches with more than **65,536 eligible documents**. | Redesign eligibility/filter synchronization before targeting this scale. |
| Large documents | DV-01 loses indexable content; extraction and OCR can be CPU/memory intensive. | Separate full indexing from preview limits, stream where feasible, and benchmark OCR. |
| Concurrent uploads | Browser import loop is sequential, while backend upload staging and parsing consume disk/CPU. | Load-test bounded concurrency; retain per-file limits. |
| Multiple users or backend workers | Worker recovery resets processing rows; startup cleanup removes `.part` files; chat locks and generation state live in process memory. A second process can interfere with active work. | Enforce single-process deployment now. Use leases/ownership and shared coordination before multi-worker support. See `backend/app/documents/processing.py:92`, `storage.py:169`, and `backend/app/main.py:117`. |
| Long chat history | Recent history and context are bounded, limiting prompt growth. Limits are character-based rather than a combined model-token budget. | Measure actual prompt tokens and test long histories and truncation. |
| Concurrent AI requests | Generation is limited by an in-process semaphore; default is one. CPU inference can create a queue and long waits. | Provide queue feedback and benchmark target hardware before increasing concurrency. |
| Large exports | ZIP construction and browser Blob buffering can require substantial temporary disk and memory; audit CSV is streamed server-side. | Bound bundle sizes and test cancellation and storage exhaustion. |
| Frontend bundle | Production build was not run in this audit because it writes `dist`. The prior turn’s build reported a large-chunk warning; this is historical context, not a current audit result. | Measure the current production bundle in an authorized disposable environment and split routes only if needed. |

## 7. Missing essential features

For a reliable local release:

1. **Index completeness and integrity reporting:** distinguish fully indexed, partially indexed, failed, and missing-index conditions.
2. **Tested backup and restore:** cover PostgreSQL, managed originals, configuration, and index rebuild. A backup without a restore exercise is insufficient.
3. **Real ingestion and retrieval evaluation:** representative PDF, scanned image, spreadsheet, document and long-file fixtures, with measurable search and citation outcomes.
4. **Operational visibility:** processing queue age, failed jobs, index availability, audit-write failures and storage capacity.
5. **Documented single-process deployment:** prevent accidental multi-worker startup until worker ownership and chat coordination are redesigned.
6. **Recovery and upgrade testing:** migrations, interrupted processing, OpenSearch loss and model unavailability.

For shared deployment, authentication, authorization, protected service access and user/document isolation become essential prerequisites.

## 8. Optional enhancements

These should follow reliability work and depend on user demand:

- Document tags and editable metadata.
- Trash/recovery and document versioning.
- Saved searches and relevance feedback.
- Conversation export and organization.
- Administrative queue and model-configuration screens.
- Search suggestions and analytics.

The existing bulk upload, selected-document chat, audit page, retry, cancellation and reindex command mean those capabilities should be improved and validated rather than rebuilt.

## 9. UI/UX improvements

- **Documents:** resolve hidden selections after filtering; make the “header checkbox selects loaded Ready documents” scope clear. Show when indexing is incomplete and whether a preview is extracted text.
- **Search:** distinguish “no matches” from “index unavailable” and clarify that result totals can be bounded by retrieval candidates.
- **AI Chat:** continue labeling attribution shares as estimates. Make fallback/extractive answers visibly distinct from model-generated summaries, without suggesting lexical matching proves factual correctness.
- **Audit Activity:** explain that entries are best effort and import summaries are browser-reported. Show operational failures in user-readable form.
- **Accessibility:** code includes labels, MUI controls, dialogs and responsive navigation, but keyboard navigation, screen-reader behavior, focus management and contrast were **not verified in a browser**.
- **Responsive behavior:** breakpoints and table scrolling are implemented, but no live visual audit at mobile/tablet sizes was performed.

## 10. Testing results

No database migrations, application startup, index operations, uploads, or destructive tests were run.

| Check | Command | Result |
|---|---|---|
| Frontend lint | `npm.cmd run lint` | **Passed** in this audit. |
| Frontend type checking | `.\node_modules\.bin\tsc.cmd --noEmit --incremental false` | **Passed** in this audit. |
| Installed frontend package inventory | `npm.cmd list --depth=0` | **Completed**; versions are in Section 2. |
| Backend lint | `.\.venv\Scripts\ruff.exe check --no-cache app tests` | **Not run successfully:** Windows returned access denied when starting the executable. |
| Backend test runner availability | `.\.venv\Scripts\python.exe -m pytest --version` | **Not run successfully:** environment points to a Windows Store Python executable that the audit session could not start. |
| Backend automated tests | Not run | Backend Python was unavailable. |
| Frontend automated tests | Not run | Avoided test-runner cache or other filesystem writes under the audit-only constraint. |
| Production build | Not run | Project build writes generated files to `dist`, conflicting with the instruction not to create or modify project files during the audit. |
| Live PostgreSQL/OpenSearch/Ollama, OCR and browser integration | Not run | Would require starting or exercising services and potentially changing data. |
| Load, security and accessibility tests | Not run | No isolated environment or authorization to alter state was provided. |

The repository contains backend tests for document storage, search, chat scope/attribution, audit, migrations and OCR, plus frontend tests for several UI flows. The OCR tests inspected replace the converter with a mock; they do not demonstrate recognition of a real scanned document. Search evaluation fixtures exist, but their current results were not reproduced.

**Working-tree observation:** the initial Git status showed staged changes, including OCR-related files. A later status check returned clean. No Git operation or intentional project-file change was made during the audit; the change in status appeared to occur outside it. Check this report against the exact revision intended for release.

## 11. Technical debt

- **Large orchestration modules:** `backend/app/chat/routes.py:1118` combines HTTP handling, retrieval, prompting, streaming, attribution and persistence, increasing regression risk.
- **Extractor concerns are coupled:** preview truncation is reused for index content, producing DV-01.
- **Process-local coordination:** chat locks, cancellation state and worker recovery prevent straightforward horizontal scaling.
- **Special-case chat behavior:** filename-based policy listing and structured/extractive fallbacks need explicit tests and product documentation.
- **Dependency declaration:** `backend/app/documents/extraction.py:11` imports `openpyxl`, while it is not listed as a direct dependency in `backend/pyproject.toml`. It currently appears in the lockfile through other packages; relying on a transitive dependency is fragile.
- **Documentation drift:** OCR and model-default instructions do not match the inspected code.
- **Type and quality gaps:** frontend TypeScript is strict and passed checking; Python has type annotations, but no backend type-checking command was verified.

## 12. Prioritized implementation roadmap

| Order | Priority | ID | Work and value | Dependencies | Complexity |
|---:|---|---|---|---|---|
| 1 | P1 | DV-01 | Preserve complete indexable content or visibly mark incomplete indexing; restores search/chat trust. | Representative long-file fixtures and reindex plan. | Large |
| 2 | P1 | DV-02 | Report missing index as an operational failure; prevents misleading “no results.” | Index health/recovery semantics. | Small–Medium |
| 3 | P1 | REL-01 | Test backup, restore, interrupted processing and reindex recovery; reduces data-loss risk. | Isolated PostgreSQL/OpenSearch environment. | Large |
| 4 | P1 | SEC-03 / DV-04 | Harden XML validation at the upload boundary. | Adversarial parser tests. | Small |
| 5 | P1 | AI-01 | Establish a repeatable RAG evaluation set covering source recall, unsupported claims, multiple documents and OCR. | Stable representative corpus. | Large |
| 6 | P1 for shared deployment | SEC-01 / SEC-02 | Add identity, authorization, service protection and access isolation. | Defined deployment and user model. | Large |
| 7 | P2 | DV-03 | Fix hidden document selections and test filter transitions. | None. | Small |
| 8 | P2 | DV-05 | Clarify or redesign bounded search totals and pagination. | Search requirements and corpus benchmarks. | Medium–Large |
| 9 | P2 | REL-02 | Enforce/document one worker; design leases and shared coordination before scaling processes. | Deployment target and recovery tests. | Medium–Large |
| 10 | P2 | DV-06 | Bound selected-download size and improve large-download behavior. | Expected document and bundle sizes. | Medium |
| 11 | P2 | SEC-04 | Monitor audit write failures and document best-effort semantics. | Logging/monitoring approach. | Medium |
| 12 | P2 | UX-01 | Conduct browser accessibility and responsive-flow testing. | Test environment and assistive-technology matrix. | Medium |
| 13 | P2 | DV-07 / TD-01 | Reconcile documentation and direct dependencies with actual code. | OCR integration verification. | Small |
| 14 | P3 | PROD-01 | Add tags, versioning, saved searches or conversation export when justified by usage. | Product requirements. | Medium–Large |

No confirmed unconditional P0 vulnerability was established in this audit. The absence of authentication becomes release-blocking if the application is exposed to untrusted users or a network.

## 13. Final recommendation

1. **Is the architecture good?** Yes for a local single-user MVP: its separation of metadata, files, indexing and retrieval is reasonable. Process-local coordination and lack of authorization limit expansion.
2. **Which features are genuinely production-ready?** None can be certified from this audit alone. Several core paths are implemented and have tests, but live end-to-end, recovery and security checks were not executed here.
3. **Which modules need immediate attention?** Extraction/index completeness, missing-index handling, recovery procedures and RAG evaluation.
4. **Biggest security risks?** Exposing an unauthenticated application or security-disabled OpenSearch, relying on a best-effort activity log for security evidence, and processing untrusted documents without sufficient adversarial testing.
5. **What next?** Fix DV-01 and DV-02, then run isolated ingestion/search/chat and recovery tests against representative documents.
6. **What should not be changed?** Preserve the existing architecture and API contracts unless evidence supports a change. Reuse the shared retrieval pipeline, managed UUID storage and per-message source snapshots.
7. **What can wait?** Cosmetic redesign, broad microservice changes, versioning, advanced analytics and other optional features.
8. **Ready for real users?** Appropriate only for controlled local evaluation with non-critical data until completeness and recovery are verified. It is not ready for untrusted or multi-user access.
9. **Roadmap to production readiness:** fix correctness → validate recovery and RAG quality → add operational monitoring → harden the deployment boundary → add authentication and authorization if shared use is required → perform load, accessibility and security validation.
