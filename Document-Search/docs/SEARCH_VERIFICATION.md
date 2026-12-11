# Phase 4 search verification

## Manual browser checklist for this milestone

These checks are **NOT VERIFIED** until performed by the user. Start the services using README instructions and open `http://127.0.0.1:5173`. The first three checks use the existing sample documents `support_sla.txt`, `leave_policy.pdf`, and `security_policy.docx`; upload them from the repository's `documents` directory if they are not already in the library, then wait for Ready. Existing identical files will be skipped.

1. Open Search. Leave the query blank: the Search button should be disabled. While the model status is Loading, select Keyword and search `P1`: `support_sla.txt` should appear. Semantic and Hybrid show model loading; once Ready, select each and search `P1` again.
2. In Keyword mode search `"recovery time objective"`: `backup_policy.txt` should appear if uploaded. Search `zzzxqvnonexistentterm`: the page should show “No matching passages found.”
3. In Hybrid mode search `How many days off can staff take each year?`: `leave_policy.pdf` should be among the relevant results. Check its snippet and page 1 reference. Click Preview passage and confirm the PDF and page; close it, click Download, and confirm the downloaded PDF opens.
4. In Keyword mode search `MULTI-FACTOR AUTHENTICATION`: `security_policy.docx` should appear. Preview its extracted text and download the original DOCX. Confirm the search mode and query controls work at a narrow browser width.
5. To test pagination, optionally upload the 30 synthetic files under `tests/fixtures/business_corpus` and wait until Ready. Search `within` in Keyword mode; if more than ten documents are returned, navigate to page two and back and confirm distinct document results and stable totals. If fewer than eleven match, use another term present in at least eleven Ready documents; otherwise record pagination as not verified.
6. With no documents processing, stop OpenSearch using `docker compose stop opensearch`, submit a Keyword query, and confirm the error snackbar. Restore it using `docker compose up -d --wait opensearch`, then submit `P1` again without restarting FastAPI; the result should return. Record browser version, viewport, observed behavior and any failures.

## Follow-up independent queries and recovery (2026-12-10)

**Phase 4 remains incomplete.** The original 34 queries remain the calibration set. The separate [19-query validation set](../tests/fixtures/search-validation.json) has 13 positive and six negative queries, including one ambiguous query with four relevant documents. Its [per-query results](../tests/fixtures/search-validation-results.json) were collected independently of the calibration queries, but use the same six indexed documents; the requested expanded document corpus and broader held-out evaluation remain open. Each unlabeled document is counted as irrelevant, which may overstate errors for partially relevant results.

| Mode | Top-1 / 13 | Top-3 / 13 | Document recall | Precision@3 | Precision@5 | Negatives empty | Irrelevant / returned | Median warm time |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Keyword | 10 | 13 | 16/16 | 0.263 | 0.168 | 2/6 | 29/45 | 21.09 ms |
| Semantic | 12 | 12 | 12/16 | 0.211 | 0.126 | 6/6 | 5/17 | 203.10 ms |
| Hybrid | 13 | 13 | 16/16 | 0.263 | 0.168 | 2/6 | 31/47 | 208.46 ms |

Precision@k is the macro average across all 19 queries of relevant returned documents in the first k positions divided by k, including negative queries and unfilled positions. Recall is the number of labeled relevant documents returned divided by the total labeled relevant documents. These numbers are not directly comparable with the earlier 34-query calibration table because the query set and recall definition differ. The result implementation did not change during this follow-up; therefore the validation scores are the before and after scores for this iteration.

The standard-analyzed OR query matched common words such as “for”, “to”, and “and” in the earlier negative queries. On the 34-query calibration set, requiring `2<75%` terms improved negative rejection from 7/10 to 10/10 but reduced keyword positive recall from 23/24 to 12/24. Applying the built-in English search analyzer produced 10/10 negative rejection but reduced recall to 16/24; stemming against the existing standard-analyzed index is a likely mismatch. Neither alternative was applied. BM25 field and phrase boosts remain in place, and semantic score 0.76 remains configurable. Common-word keyword and hybrid false positives remain a **FAIL**, and semantic recall on validation is not yet sufficient evidence for completion.

A real OpenSearch temporary index contained 230 chunks: two Ready-document chunks and 228 belonging to failed, queued, or absent document IDs, exceeding the candidate limit of 10. All three API modes found both eligible documents across two pages and the temporary index was deleted. This used an isolated SQLite metadata database and a real indexed embedding with a substituted query encoder; concurrent status changes, multi-chunk grouping saturation, and actual BGE inference in this scenario remain unverified. Outage and same-backend recovery passed: keyword search returned HTTP 503 after the OpenSearch container stopped and HTTP 200 after it recovered; the FastAPI process ID was unchanged.

The model profile explicitly used locally cached files: cache resolution 1 ms, Transformers import 10,484 ms, tokenizer load 156 ms, Sentence Transformers import 12,805 ms, model initialization 2,230 ms, first embedding 159 ms, and a warm embedding 117 ms. This local-only profile does not prove the production loader makes no remote metadata checks or explain the previous 173-second observation. Background preload was not enabled; readiness/loading-state UX and production-path profiling remain open. A lock now serializes shared model initialization; an eight-thread unit test observed one construction.

No authorized browser automation tool is available in this session, and the previous headless Edge launch was rejected by execution policy. Browser checks remain **NOT VERIFIED**. Manual checklist:

1. Start PostgreSQL, OpenSearch, FastAPI, and Vite as described in the README. Open `http://127.0.0.1:5173`, select Search, and confirm an empty query cannot be submitted.
2. Select Keyword, search for `P1`, and confirm a result with a highlighted snippet and the expected filename. Switch to Semantic and Hybrid and repeat; each should show its mode's results and response time.
3. Search for a random string in Keyword mode and confirm the empty-result message. During a slower Semantic or Hybrid request, confirm the progress indicator and disabled Search button.
4. Open a PDF result's Preview passage action and confirm the correct document and page; close it and download the original, confirming the file opens. Repeat for TXT or DOCX.
5. With at least 11 relevant indexed documents, search with more than 10 results, move to page two, and confirm distinct documents and stable totals; return to page one.
6. With no indexing jobs active, stop OpenSearch, submit a keyword search, and confirm the error snackbar. Restart OpenSearch, wait for health, and repeat the search without restarting FastAPI; results should return.

Record browser, viewport, inputs and observed results; do not mark these checks passed without performing them. Ruff and 28 pytest checks passed. Frontend lint and production build status is recorded in the progress log.

## Follow-up calibration and verification (2026-12-10)

The reproducible [34-query labeled set](../tests/fixtures/search-evaluation.json) contains 24 positive queries and 10 unrelated or random queries over six existing documents. [Measured post-change results](../tests/fixtures/search-evaluation-results.json) list every query and returned document. Each positive has one labeled expected document; all other documents are counted as irrelevant. These labels are approximate, and the same set was used to select the cutoff, so the results are not an independent evaluation.

| Semantic OpenSearch score cutoff | Positive recall | Negative queries with no results | Labeled irrelevant returned results / all returned |
|---:|---:|---:|---:|
| 0 (before filtering) | 24/24 | 0/10 | 180/204 |
| 0.72 | 24/24 | 10/10 | 42/66 |
| 0.74 | 24/24 | 10/10 | 22/46 |
| 0.76 | 24/24 | 10/10 | 13/37 |
| 0.78 | 23/24 | 10/10 | 4/27 |
| 0.80 | 20/24 | 10/10 | 1/21 |

The 0.76 starting value was selected on this set to retain all labeled positives while rejecting the negative-only queries. It is an OpenSearch Lucene cosine k-NN **score**, not a raw cosine threshold. Keyword results are not subjected to this cutoff; semantic candidates are filtered before RRF. A held-out, more diverse corpus is necessary to estimate recall and set a robust value for another collection.

| Mode after change | Top-1 / 24 positives | Top-3 / 24 | Recall / 24 | Negative queries empty / 10 | Irrelevant / all results | Median warm response |
|---|---:|---:|---:|---:|---:|---:|
| Keyword | 22 | 23 | 23 | 7 | 38/61 | 17.14 ms |
| Semantic | 24 | 24 | 24 | 10 | 13/37 | 183.28 ms |
| Hybrid | 24 | 24 | 24 | 7 | 43/67 | 183.09 ms |

All returned document IDs were unique in these runs. Three negative keyword queries matched common words, and hybrid preserved those BM25 matches; this is an unresolved relevance issue. The top-1 and recall numbers should not be generalized beyond this corpus. The first semantic request after a restart took 173,106 ms on this run; prior warm results were faster. The cached model is reused, but startup preloading was not introduced because this observed cold load would delay startup significantly and concurrent resource use has not been evaluated.

Keyword and k-NN requests now include the Ready-ID filter before the candidate limit, and results are checked against PostgreSQL again before return. A live OpenSearch k-NN request confirmed that a Ready ID returns its vector and a nonexistent ID yields zero hits. Full saturation tests with stale, failed, and deleted chunks and pagination remain pending. A separate backend pointed at an unavailable OpenSearch endpoint returned HTTP 503; the normal healthy backend returned 200. Same-instance recovery and browser error handling are not verified.

Ruff and 27 pytest checks passed; frontend lint and TypeScript/Vite production build passed, with the existing Vite bundle-size warning. Browser verification is incomplete: the attempted headless Edge launch was rejected by the execution policy. Search UI controls, loading, empty state, preview, download and pagination have therefore not been verified in this follow-up. Phase 4 remains in progress; Phase 5 is not ready.

2026-12-10. Live local FastAPI, PostgreSQL and OpenSearch, with six existing Ready documents: two PDFs, two DOCX files and two TXT files. Each labeled query has one expected document. Times are server-reported milliseconds; the first semantic request includes cold model loading. PASS means the expected document was returned in the top three, not that every returned document was relevant.

| Mode | Query | Expected document | Actual returned documents (rank order) | Expected rank | Time (ms) | Status |
|---|---|---|---|---:|---:|---|
| keyword | P1 | support_sla.txt | support_sla.txt | 1 | 23.44 | PASS |
| keyword | "recovery time objective" | backup_policy.txt | backup_policy.txt | 1 | 12.59 | PASS |
| keyword | How much paid annual vacation do employees receive? | leave_policy.pdf | leave_policy.pdf | 1 | 16.92 | PASS |
| keyword | hotel lodging expense reimbursement | travel_policy.pdf | travel_policy.pdf | 1 | 12.55 | PASS |
| keyword | project_atlas.docx | project_atlas.docx | project_atlas.docx | 1 | 12.05 | PASS |
| keyword | MULTI-FACTOR AUTHENTICATION | security_policy.docx | security_policy.docx | 1 | 11.07 | PASS |
| semantic | P1 | support_sla.txt | support_sla.txt, security_policy.docx, backup_policy.txt, travel_policy.pdf, leave_policy.pdf, project_atlas.docx | 1 | 9985.40 | PASS |
| semantic | "recovery time objective" | backup_policy.txt | backup_policy.txt, support_sla.txt, project_atlas.docx, travel_policy.pdf, security_policy.docx, leave_policy.pdf | 1 | 75.29 | PASS |
| semantic | How much paid annual vacation do employees receive? | leave_policy.pdf | leave_policy.pdf, travel_policy.pdf, backup_policy.txt, security_policy.docx, project_atlas.docx, support_sla.txt | 1 | 78.51 | PASS |
| semantic | hotel lodging expense reimbursement | travel_policy.pdf | travel_policy.pdf, leave_policy.pdf, security_policy.docx, backup_policy.txt, support_sla.txt, project_atlas.docx | 1 | 73.67 | PASS |
| semantic | project_atlas.docx | project_atlas.docx | project_atlas.docx, travel_policy.pdf, backup_policy.txt, security_policy.docx, support_sla.txt, leave_policy.pdf | 1 | 71.54 | PASS |
| semantic | MULTI-FACTOR AUTHENTICATION | security_policy.docx | security_policy.docx, support_sla.txt, travel_policy.pdf, backup_policy.txt, leave_policy.pdf, project_atlas.docx | 1 | 57.62 | PASS |
| hybrid | P1 | support_sla.txt | support_sla.txt, security_policy.docx, backup_policy.txt, travel_policy.pdf, leave_policy.pdf, project_atlas.docx | 1 | 61.04 | PASS |
| hybrid | "recovery time objective" | backup_policy.txt | backup_policy.txt, support_sla.txt, project_atlas.docx, travel_policy.pdf, security_policy.docx, leave_policy.pdf | 1 | 64.01 | PASS |
| hybrid | How much paid annual vacation do employees receive? | leave_policy.pdf | leave_policy.pdf, travel_policy.pdf, backup_policy.txt, security_policy.docx, project_atlas.docx, support_sla.txt | 1 | 83.16 | PASS |
| hybrid | hotel lodging expense reimbursement | travel_policy.pdf | travel_policy.pdf, leave_policy.pdf, security_policy.docx, backup_policy.txt, support_sla.txt, project_atlas.docx | 1 | 86.74 | PASS |
| hybrid | project_atlas.docx | project_atlas.docx | project_atlas.docx, travel_policy.pdf, backup_policy.txt, security_policy.docx, support_sla.txt, leave_policy.pdf | 1 | 88.26 | PASS |
| hybrid | MULTI-FACTOR AUTHENTICATION | security_policy.docx | security_policy.docx, support_sla.txt, travel_policy.pdf, backup_policy.txt, leave_policy.pdf, project_atlas.docx | 1 | 66.07 | PASS |

Additional checks:

| Mode | Query | Expected document | Actual returned documents | Expected rank | Time (ms) | Status |
|---|---|---|---|---:|---:|---|
| semantic | How many days off can staff take each year? | leave_policy.pdf | leave_policy.pdf, backup_policy.txt, security_policy.docx, travel_policy.pdf, support_sla.txt, project_atlas.docx | 1 | 96.48 | PASS |
| hybrid | How many days off can staff take each year? | leave_policy.pdf | leave_policy.pdf, backup_policy.txt, travel_policy.pdf, security_policy.docx, support_sla.txt, project_atlas.docx | 1 | 89.89 | PASS |
| keyword | "recovery objective" | None | None | N/A | 7.61 | PASS |
| semantic | spaceship lunar propulsion engine | None | project_atlas.docx, travel_policy.pdf, support_sla.txt, security_policy.docx, backup_policy.txt, leave_policy.pdf | N/A | 68.28 | FAIL |
| hybrid | spaceship lunar propulsion engine | None | project_atlas.docx, travel_policy.pdf, support_sla.txt, security_policy.docx, backup_policy.txt, leave_policy.pdf | N/A | 71.72 | FAIL |

Top-1 and Top-3 accuracy are both 6/6 (100%) for each mode on the six shared labeled positive queries; semantic and hybrid are 7/7 including the additional paraphrase. The six-query corpus is too small to estimate general retrieval quality. There were no duplicate document IDs in the positive results. Keyword search returned zero hits for a nonsense term; semantic and hybrid returned all six. Empty queries returned HTTP 422 in all three modes.

All six samples were already indexed before the run. A separately uploaded synthetic TXT reached Ready and appeared in all three modes, then disappeared from all three immediately after deletion. Page-size-one pagination returned distinct first and second documents in each mode. Preview requests for PDF, DOCX and TXT returned HTTP 200; the PDF result reported page 1, the TXT result reported offsets 0?141, and their excerpts matched the inspected source content. The DOCX result has no page reference, consistent with available metadata.

Relevance limitation: vector k-NN returns nearest neighbors even for unrelated inputs, and hybrid carries them forward. A fixed threshold was not guessed from this tiny corpus because it could discard valid paraphrases. The prior database reset also left stale chunks in OpenSearch; filtering after the candidate window may reduce recall if stale or non-Ready chunks fill it. Large-corpus recall, browser interaction, and outage verification remain open. Phase 4 remains in progress.

Quoted keyword phrases now require an exact analyzed phrase; in hybrid mode semantic results can still be returned without that phrase. Server response time excludes browser rendering and is not a production benchmark.
