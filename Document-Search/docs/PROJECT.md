# Project requirements

The MVP serves one person working with a local collection of English-language documents. They can find relevant passages through natural-language search and revisit earlier searches.

## User workflows

- Upload supported documents from the document library: PDF, DOCX, TXT, XLSX, CSV, MD/Markdown, JSON, HTML/HTM, PPTX, XML, and TSV. List documents, see processing status and actionable failure messages, retry failures, preview content, download the original, and delete managed copies.
- Choose a local folder in the browser. Import supported files from it and its subfolders, skip identical files, and report accepted, skipped, and failed files. Imported originals remain intact.
- Search indexed content using BM25 and semantic similarity combined with reciprocal rank fusion. Results show a title, relevant excerpt, source location, and link to the document.
- View, rerun, and remove earlier searches or clear the search history.

## MVP acceptance

- A representative supported document (including PDF, DOCX, TXT, and the newly added structured formats) reaches Ready, can be previewed and downloaded, and appears for relevant keyword or paraphrase queries.
- Scanned PDFs without text, empty files, and corrupt inputs surface a failure. Pending jobs survive a restart, and retries avoid duplicate index entries.
- Search results open the correct source locations. Deleting a document removes it from subsequent search results.
- Search history survives a browser refresh. Rerunning a query uses the current index.

AI chatbot features, RAG answer generation, saved chat, authentication, RBAC, OCR, external cloud connectors, advanced reranking, application caching, and production deployment are outside the MVP. Document processing and embeddings run locally. See the [architecture](ARCHITECTURE.md) and [verification plan](PLAN.md).
