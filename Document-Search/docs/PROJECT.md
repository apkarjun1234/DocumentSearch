# Project requirements

The application serves one person working with a local collection of English-language documents. They can find relevant passages, revisit searches, and ask grounded questions in persistent local AI conversations.

## User workflows

- Upload supported documents from the document library: PDF, PNG, JPG/JPEG, DOCX, TXT, XLSX, CSV, MD/Markdown, JSON, HTML/HTM, PPTX, XML, and TSV. List documents, see processing status and actionable failure messages, retry failures, preview content, download the original, and delete managed copies.
- Choose a local folder in the browser. Import supported files from it and its subfolders, skip identical files, and report accepted, skipped, and failed files. Imported originals remain intact.
- Search indexed content using BM25 and semantic similarity combined with reciprocal rank fusion. Results show a title, relevant excerpt, source location, and link to the document.
- View, rerun, and remove earlier searches or clear the search history.
- Use a repository dashboard for document counts, stored bytes, upload activity, type distribution, current processing status, recent documents, and direct upload/browse/search actions. Repository update/delete event history is not currently part of the data model.

## MVP acceptance

- A representative supported document (including PDF, DOCX, TXT, and the newly added structured formats) reaches Ready, can be previewed and downloaded, and appears for relevant keyword or paraphrase queries.
- Scanned PDFs and images with recognizable text can be processed locally; empty, unreadable, and corrupt inputs surface a failure. Pending jobs survive a restart, and retries avoid duplicate index entries.
- Search results open the correct source locations. Deleting a document removes it from subsequent search results.
- Search history survives a browser refresh. Rerunning a query uses the current index.

Authentication, RBAC, external cloud connectors, production deployment, and saved chat templates are outside the current MVP. Document processing, OCR, and embeddings run locally. See the [architecture](ARCHITECTURE.md) and [verification plan](PLAN.md).

## AI chat scope

The approved scope includes local Ollama inference with Qwen3 4B, retrieval-grounded streaming answers, validated citations, and persistent single-user conversations. Chat uses the existing Ready document search index and does not write internal retrievals to ordinary search history. Conversation and message history persist in PostgreSQL; citations snapshot chunk and source metadata so references remain meaningful after a source file is removed.
