# Technology stack

| Layer | Selection |
|---|---|
| Web | React 19, TypeScript, Vite, MUI with Emotion, Node.js 22.12+ on the 22.x line, npm |
| API and dependencies | Python 3.12, FastAPI, uv |
| Persistence | PostgreSQL 17 on the host, SQLAlchemy 2.0, psycopg 3, Alembic |
| Search | Single-node OpenSearch 3.x in Docker Compose under Docker Desktop and WSL2, opensearch-py, BM25, cosine k-NN, Python RRF |
| Extraction and storage | Docling for PDF and DOCX, Python UTF-8 reader for TXT, local filesystem for originals and preview text |
| Embeddings | Sentence Transformers with CPU PyTorch and BAAI/bge-base-en-v1.5 |
| Checks | Ruff, pytest, ESLint, TypeScript checks, Vite build |

PostgreSQL provides durable state with transactional job updates. OpenSearch supports both retrieval methods on one chunk index. Python-side fusion makes the component rankings independently testable. Use public dependency and model downloads during setup and local processing at runtime. No paid AI API is required.

## Compatibility evidence and validation

- Vite documents Node.js 22.12+ on the selected line. MUI supports React 19 and documents its Emotion dependencies. [Vite prerequisites](https://vite.dev/guide/), [MUI installation](https://mui.com/material-ui/getting-started/installation/)
- SQLAlchemy 2.0 documents its psycopg 3 dialect. Verify connections to the selected PostgreSQL build and a clean Alembic upgrade. [SQLAlchemy PostgreSQL dialect](https://docs.sqlalchemy.org/en/20/dialects/postgresql.html)
- PyTorch documents Windows support for Python 3.12. Docling documents PDF and DOCX support and configurable OCR. Verify both libraries in the same Windows CPU lockfile and actually parse representative files. [PyTorch setup](https://pytorch.org/get-started/locally/), [Docling formats](https://docling-project.github.io/docling/usage/supported_formats/), [Docling pipeline options](https://docling-project.github.io/docling/reference/pipeline_options/)
- BGE base English v1.5 outputs 768 dimensions and supports a 512-token sequence. Use normalized embeddings and the model-card query instruction for short-query retrieval, with plain passage text for document embeddings. Verify the OpenSearch vector mapping and both retrieval paths. [BGE model card](https://huggingface.co/BAAI/bge-base-en-v1.5), [OpenSearch vector mapping](https://docs.opensearch.org/latest/mappings/supported-field-types/knn-vector/), [OpenSearch RRF](https://docs.opensearch.org/latest/vector-search/ai-search/hybrid-search/rrf/)

Exact dependency and image pins remain pending. Record the resolved versions, model revisions or digests, and smoke-test results in [progress](PROGRESS.md) during Phase 1.

## Local resource budget

Plan for Windows x64 and CPU embeddings with 16 GB RAM as an initial estimate and 32 GB for more headroom. Budget memory for PyTorch, Docling, PostgreSQL, and OpenSearch under WSL2, and disk for model caches, images, environments, originals, extracted text, and index growth. Check WSL2 resources and OpenSearch's `vm.max_map_count`. [OpenSearch Docker setup](https://docs.opensearch.org/latest/install-and-configure/install-opensearch/docker/)

Start with one ingestion worker and bounded embedding batches. Measure peak RAM, disk usage, and cold and warm timings for representative documents and queries before setting performance targets.

## Approved AI chat additions

Ollama provides local inference for the installed `qwen3:4b` model through a reusable async HTTPX provider. The FastAPI backend streams responses to React using SSE. Chat rendering uses react-markdown and remark-gfm; raw HTML remains disabled. Conversations and message/source snapshots use the existing PostgreSQL, SQLAlchemy, and Alembic stack. Retrieval uses the existing hybrid OpenSearch service and BGE model; chat does not add a second vector store or write normal search history.
