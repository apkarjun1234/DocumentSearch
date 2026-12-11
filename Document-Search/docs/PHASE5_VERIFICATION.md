# Search history manual verification

Phase 5 remains in progress. These browser checks have not yet been performed for this implementation. Use the existing local services and open `http://127.0.0.1:5173`. Wait for the search model and any enabled reranker to report Ready.

1. Open Search and confirm the history panel is visible on the right (or beneath search on mobile), with the history filters on the left. Submit `P1`. Confirm matching results appear and a new history entry shows a result count, elapsed time and timestamp. Refresh the browser and confirm the entry and `/search` page remain.
2. Submit `zzzxqvnonexistentterm`; if the search returns zero results, confirm a zero-result history entry appears. Submit an empty query and confirm no entry is created. If the search returns nonzero results, use a query that produces zero results instead and record it.
3. Filter by `P1`, use date ranges containing and excluding the entry's UTC date, and try Newest and Oldest. Confirm matching records, counts, and page changes. Create more than ten searches if necessary to test pagination.
4. Select **Run search** on an entry. Confirm Search opens and executes the query again, returns current results, and creates a new history entry. If testing an entry created via the Keyword or Semantic API, confirm that mode is retained on the new history entry.
5. Delete one disposable history entry and confirm the confirmation dialog, removal, success notification, and persistence after reload. To test **Clear history**, confirm that it removes all application history, not only the current filter, then reload to verify. Use only entries you intend to remove.
6. Exercise search errors and recovery, loading states, keyboard navigation, and history filters and dialogs at desktop, tablet, and mobile widths. Confirm a failed search does not appear in history.
   Select a result's **Preview passage** and confirm the preview replaces history on the right, shows the correct document and page, and **Back to history** restores the history panel and its filters. On mobile, confirm the preview scrolls into view.
7. To verify database-restart persistence, retain a disposable history entry, restart the PostgreSQL service in an authorized maintenance window, restore any stopped application services, and confirm the entry remains. A database restart can interrupt other applications using the same server.

Record the browser/version, viewport, each result, and any error details. The Phase 4 search relevance and manual-verification issues in [SEARCH_VERIFICATION.md](SEARCH_VERIFICATION.md) are separate and remain open.
