import logging
import math
import re
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from time import perf_counter
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Request
from opensearchpy import NotFoundError, OpenSearchException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.audit.service import record_event
from app.documents.chunks import embedding_model
from app.documents.formats import FORMATS
from app.documents.http import DocumentRoute, error
from app.documents.model import Document
from app.search.history import record_history
from app.search.rerank import rerank

router = APIRouter(prefix="/api/v1", tags=["search"], route_class=DocumentRoute)
logger = logging.getLogger(__name__)
RANK_CONSTANT = 60
DOCUMENT_FORMATS = frozenset(fmt.name for fmt in FORMATS)
SOURCE_FIELDS = [
    "document_id",
    "chunk_id",
    "text",
    "page_start",
    "page_end",
    "char_start",
    "char_end",
]


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    mode: Literal["keyword", "semantic", "hybrid"] = "hybrid"
    page: int = Field(default=1, ge=1, le=100)
    page_size: int = Field(default=10, ge=1, le=50)
    execution_id: UUID | None = None
    formats: list[str] | None = Field(default=None, max_length=64)
    from_date: date | None = None
    to_date: date | None = None
    record_history: bool = True
    chunk_limit: int | None = Field(default=None, ge=1, le=20)

    @model_validator(mode="after")
    def valid_date_range(self) -> "SearchRequest":
        if self.from_date and self.to_date and self.from_date > self.to_date:
            raise ValueError("From Date must not be later than To Date.")
        return self

    @field_validator("query")
    @classmethod
    def strip_query(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Enter a search query.")
        return value

    @field_validator("formats")
    @classmethod
    def clean_formats(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned = [item.strip().lower() for item in value if item.strip()]
        unsupported = sorted(set(cleaned) - DOCUMENT_FORMATS)
        if unsupported:
            raise ValueError(
                "Unsupported format filter: " + ", ".join(unsupported) + "."
            )
        return cleaned or None


class MatchingChunk(BaseModel):
    chunk_id: str
    snippet: str
    full_text: str | None = Field(default=None, exclude=True)
    keyword_score: float | None = Field(default=None, exclude=True)
    semantic_score: float | None = Field(default=None, exclude=True)
    matched_modes: list[str] | None = Field(default=None, exclude=True)
    score: float
    page_start: int | None
    page_end: int | None
    char_start: int | None
    char_end: int | None


class SearchResult(BaseModel):
    document_id: UUID
    title: str
    format: str
    score: float
    chunks: list[MatchingChunk]


class SearchResponse(BaseModel):
    results: list[SearchResult]
    total: int
    page: int
    page_size: int
    took_ms: float
    candidate_limit: int
    results_scope: Literal["ranked_candidates"] = "ranked_candidates"
    candidate_limit_reached: bool = False
    has_next_page: bool = False


def fuse(rankings: list[list[dict]]) -> list[dict]:
    scores: dict[str, float] = defaultdict(float)
    hits: dict[str, dict] = {}
    for ranking in rankings:
        for rank, hit in enumerate(ranking, 1):
            scores[hit["_id"]] += 1 / (RANK_CONSTANT + rank)
            hits[hit["_id"]] = hit
    return [
        {**hits[key], "_score": scores[key]}
        for key in sorted(scores, key=lambda key: (-scores[key], key))
    ]


def snippet(content: str, query: str) -> str:
    lowered = content.lower()
    words = re.findall(r"\w+", query.lower())
    position = min((lowered.find(word) for word in words if word in lowered), default=0)
    start = max(0, position - 100)
    end = min(len(content), start + 360)
    return (
        ("…" if start else "")
        + content[start:end].strip()
        + ("…" if end < len(content) else "")
    )


_STOPWORDS = frozenset(
    {
        "a",
        "about",
        "above",
        "after",
        "again",
        "against",
        "all",
        "am",
        "an",
        "and",
        "any",
        "are",
        "aren",
        "as",
        "at",
        "be",
        "because",
        "been",
        "before",
        "being",
        "below",
        "between",
        "both",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "doing",
        "down",
        "during",
        "each",
        "few",
        "for",
        "from",
        "further",
        "get",
        "give",
        "got",
        "had",
        "has",
        "have",
        "having",
        "he",
        "her",
        "here",
        "hers",
        "herself",
        "him",
        "himself",
        "his",
        "how",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "itself",
        "just",
        "let",
        "like",
        "me",
        "more",
        "most",
        "my",
        "myself",
        "no",
        "nor",
        "not",
        "now",
        "of",
        "off",
        "on",
        "once",
        "only",
        "or",
        "other",
        "our",
        "ours",
        "ourselves",
        "out",
        "over",
        "own",
        "please",
        "same",
        "she",
        "should",
        "so",
        "some",
        "such",
        "tell",
        "than",
        "that",
        "the",
        "their",
        "theirs",
        "them",
        "themselves",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "to",
        "too",
        "under",
        "until",
        "up",
        "very",
        "want",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "while",
        "who",
        "whom",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
        "yours",
        "yourself",
    }
)
_RAG_QUERY_FILLER = frozenset(
    {
        "available",
        "compare",
        "content",
        "contents",
        "describe",
        "describes",
        "detail",
        "details",
        "doc",
        "docs",
        "document",
        "documents",
        "explain",
        "file",
        "files",
        "find",
        "info",
        "information",
        "library",
        "list",
        "listed",
        "mention",
        "mentioned",
        "mentions",
        "overview",
        "provide",
        "provides",
        "regarding",
        "related",
        "show",
        "summarize",
        "summary",
    }
)


def extract_content_terms(query: str, *, strip_rag_filler: bool = False) -> list[str]:
    """Extract normalized non-stopword query terms, preserving first-seen order."""
    tokens = re.findall(r"[a-zA-Z0-9]+", query.casefold())
    ignored = _STOPWORDS | _RAG_QUERY_FILLER if strip_rag_filler else _STOPWORDS
    seen: set[str] = set()
    terms: list[str] = []
    for token in tokens:
        if token in ignored or (len(token) < 2 and not token.isdigit()):
            continue
        if token not in seen:
            seen.add(token)
            terms.append(token)
    return terms


def minimum_content_matches(term_count: int) -> int:
    if term_count <= 1:
        return 1
    if term_count <= 4:
        return 2
    return max(2, math.ceil(term_count * 0.5))


def keyword_query(query: str, *, strict_content_terms: bool = False) -> dict | None:
    fields = ["title^2", "text"]
    if len(query) >= 2 and query.startswith('"') and query.endswith('"'):
        return {
            "multi_match": {"query": query[1:-1], "fields": fields, "type": "phrase"}
        }
    if strict_content_terms:
        terms = extract_content_terms(query, strip_rag_filler=True)
        if not terms:
            return None
        cleaned = " ".join(terms)
        min_match = minimum_content_matches(len(terms))
        return {
            "bool": {
                "should": [
                    {
                        "multi_match": {
                            "query": cleaned,
                            "fields": fields,
                            "minimum_should_match": str(min_match),
                        }
                    },
                    {
                        "multi_match": {
                            "query": cleaned,
                            "fields": fields,
                            "type": "phrase",
                            "boost": 2,
                        }
                    },
                ],
                "minimum_should_match": 1,
            }
        }
    return {
        "bool": {
            "should": [
                {"multi_match": {"query": query, "fields": fields}},
                {
                    "multi_match": {
                        "query": query,
                        "fields": fields,
                        "type": "phrase",
                        "boost": 2,
                    }
                },
            ],
            "minimum_should_match": 1,
        }
    }


def document_date_conditions(
    from_date: date | None, to_date: date | None
) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if from_date:
        conditions.append(
            Document.created_at >= datetime.combine(from_date, time.min, tzinfo=UTC)
        )
    if to_date and to_date < date.max:
        conditions.append(
            Document.created_at
            < datetime.combine(to_date + timedelta(days=1), time.min, tzinfo=UTC)
        )
    return conditions


def execute_search(
    payload: SearchRequest,
    request: Request,
    *,
    include_full_text: bool = False,
    strict_keyword: bool = False,
    document_ids: list[UUID] | None = None,
) -> SearchResponse:
    started = perf_counter()
    logger.info(
        "Search request received",
        extra={
            "search_mode": payload.mode,
            "search_from_date": payload.from_date.isoformat()
            if payload.from_date
            else None,
            "search_to_date": payload.to_date.isoformat() if payload.to_date else None,
            "search_page": payload.page,
        },
    )
    model_status = getattr(request.app.state, "embedding_status", "ready")
    if payload.mode != "keyword" and model_status != "ready":
        message = (
            "The search model is still loading. Try keyword search meanwhile."
            if model_status == "loading"
            else "The search model could not be loaded. Restart the backend to retry."
        )
        raise error(503, "model_" + model_status, message)
    client = request.app.state.search_client
    settings = request.app.state.settings
    if payload.mode == "hybrid" and getattr(settings, "search_rerank_enabled", False):
        status = getattr(request.app.state, "rerank_status", "loading")
        if status != "ready":
            raise error(
                503,
                "reranker_" + status,
                "The search reranker is " + status + ".",
            )
    index = settings.opensearch_documents_index
    limit = settings.search_candidate_limit
    with Session(request.app.state.engine) as session:
        eligible_query = select(Document.id).where(Document.status == "ready")
        if document_ids is not None:
            eligible_query = eligible_query.where(Document.id.in_(document_ids))
        if payload.formats:
            eligible_query = eligible_query.where(Document.format.in_(payload.formats))
        eligible_query = eligible_query.where(
            *document_date_conditions(payload.from_date, payload.to_date)
        )
        eligible = [str(value) for value in session.scalars(eligible_query)]
        if document_ids is not None and set(eligible) != {
            str(document_id) for document_id in document_ids
        }:
            raise error(
                422,
                "document_unavailable",
                "A selected document is unavailable or not indexed. "
                "Remove it or wait until it is ready.",
            )
    logger.info(
        "Search document eligibility applied",
        extra={
            "search_mode": payload.mode,
            "eligible_document_count": len(eligible),
            "date_filter_active": bool(payload.from_date or payload.to_date),
        },
    )
    if not eligible:
        return SearchResponse(
            results=[],
            total=0,
            page=payload.page,
            page_size=payload.page_size,
            took_ms=round((perf_counter() - started) * 1000, 2),
            candidate_limit=limit,
        )
    # OpenSearch's default index.max_terms_count is 65536. Fail explicitly rather
    # than silently dropping Ready documents when a local library exceeds it.
    if len(eligible) > 65536:
        raise error(
            503, "search_capacity", "The document library exceeds search capacity."
        )
    eligibility = {"terms": {"document_id": eligible}}
    logger.debug(
        "OpenSearch retrieval query uses date-eligible document IDs",
        extra={
            "search_mode": payload.mode,
            "eligible_document_count": len(eligible),
            "has_from_date": payload.from_date is not None,
            "has_to_date": payload.to_date is not None,
        },
    )
    rankings = []
    candidate_limit_reached = False
    provenance: dict[str, dict] = {}
    try:
        if not client.indices.exists(index=index):
            raise error(
                503, "index_missing",
                "The document search index is missing. "
                "Rebuild the index and reindex your documents.",
            )
        if payload.mode in ("keyword", "hybrid"):
            kw_clause = keyword_query(
                payload.query, strict_content_terms=strict_keyword
            )
            if kw_clause is not None:
                keyword = client.search(
                    index=index,
                    body={
                        "size": limit,
                        "_source": SOURCE_FIELDS,
                        "query": {
                            "bool": {
                                "must": [kw_clause],
                                "filter": [eligibility],
                            }
                        },
                    },
                )
                kw_hits = keyword["hits"]["hits"]
                candidate_limit_reached |= len(kw_hits) >= limit
                for hit in kw_hits:
                    entry = provenance.setdefault(
                        hit["_id"],
                        {"keyword_score": None, "semantic_score": None, "modes": []},
                    )
                    entry["keyword_score"] = float(hit.get("_score") or 0)
                    if "keyword" not in entry["modes"]:
                        entry["modes"].append("keyword")
                rankings.append(kw_hits)
        if payload.mode in ("semantic", "hybrid"):
            model = embedding_model()
            query = (
                "Represent this sentence for searching relevant passages: "
                + payload.query
            )
            tokens = model.tokenizer(
                query, add_special_tokens=True, truncation=False, verbose=False
            )
            if len(tokens["input_ids"]) > model.max_seq_length:
                raise error(422, "query_too_long", "The search query is too long.")
            vector = model.encode(query, normalize_embeddings=True, prompt="").tolist()
            semantic = client.search(
                index=index,
                body={
                    "size": limit,
                    "_source": SOURCE_FIELDS,
                    "min_score": settings.search_semantic_min_score,
                    "query": {
                        "knn": {
                            "embedding": {
                                "vector": vector,
                                "k": limit,
                                "filter": eligibility,
                            }
                        }
                    },
                },
            )
            sem_hits = semantic["hits"]["hits"]
            candidate_limit_reached |= len(sem_hits) >= limit
            for hit in sem_hits:
                entry = provenance.setdefault(
                    hit["_id"],
                    {"keyword_score": None, "semantic_score": None, "modes": []},
                )
                entry["semantic_score"] = float(hit.get("_score") or 0)
                if "semantic" not in entry["modes"]:
                    entry["modes"].append("semantic")
            rankings.append(sem_hits)
    except NotFoundError as exc:
        raise error(
            503, "index_missing",
            "The document search index is missing. "
            "Rebuild the index and reindex your documents.",
        ) from exc
    except OpenSearchException as exc:
        raise error(
            503, "search_unavailable", "Search is temporarily unavailable."
        ) from exc
    except (OSError, RuntimeError) as exc:
        raise error(
            503, "search_unavailable", "Search is temporarily unavailable."
        ) from exc

    hits = (
        fuse(rankings)
        if payload.mode == "hybrid"
        else (rankings[0] if rankings else [])
    )
    if payload.mode == "hybrid" and getattr(settings, "search_rerank_enabled", False):
        try:
            hits = rerank(payload.query, hits, settings.search_rerank_limit)
        except (OSError, RuntimeError) as exc:
            raise error(
                503, "reranker_unavailable", "Search reranking is unavailable."
            ) from exc
    identifiers = []
    for hit in hits:
        try:
            identifiers.append(UUID(hit["_source"]["document_id"]))
        except (KeyError, ValueError, TypeError):
            continue
    with Session(request.app.state.engine) as session:
        final_query = select(Document).where(
            Document.id.in_(identifiers), Document.status == "ready"
        )
        if document_ids is not None:
            final_query = final_query.where(Document.id.in_(document_ids))
        final_query = final_query.where(
            *document_date_conditions(payload.from_date, payload.to_date)
        )
        ready = {str(doc.id): doc for doc in session.scalars(final_query)}
        grouped: dict[str, SearchResult] = {}
        for hit in hits:
            source = hit["_source"]
            doc = ready.get(source.get("document_id"))
            if doc is None:
                continue
            score = float(hit.get("_score") or 0)
            if not math.isfinite(score):
                continue
            key = str(doc.id)
            if key not in grouped:
                grouped[key] = SearchResult(
                    document_id=doc.id,
                    title=doc.name,
                    format=doc.format,
                    score=score,
                    chunks=[],
                )
            prov = provenance.get(hit.get("_id"), {})
            grouped[key].chunks.append(
                MatchingChunk(
                    chunk_id=source["chunk_id"],
                    snippet=snippet(source["text"], payload.query),
                    full_text=source["text"] if include_full_text else None,
                    keyword_score=prov.get("keyword_score"),
                    semantic_score=prov.get("semantic_score"),
                    matched_modes=list(prov.get("modes") or []) or None,
                    score=score,
                    page_start=source.get("page_start"),
                    page_end=source.get("page_end"),
                    char_start=source.get("char_start"),
                    char_end=source.get("char_end"),
                )
            )
        documents = list(grouped.values())
        if payload.chunk_limit is not None:
            for document in documents:
                document.chunks = document.chunks[: payload.chunk_limit]
        start = (payload.page - 1) * payload.page_size
        page_results = documents[start : start + payload.page_size]
        logger.info(
            "Search response completed",
            extra={
                "search_mode": payload.mode,
                "total_match_count": len(documents),
                "page_result_count": len(page_results),
                "search_page": payload.page,
            },
        )
        return SearchResponse(
            results=page_results,
            total=len(documents),
            page=payload.page,
            page_size=payload.page_size,
            took_ms=round((perf_counter() - started) * 1000, 2),
            candidate_limit=limit,
            candidate_limit_reached=candidate_limit_reached,
            has_next_page=(
                payload.page < 100 and start + len(page_results) < len(documents)
            ),
        )


@router.post("/search", response_model=SearchResponse)
def search(
    payload: SearchRequest, request: Request, tasks: BackgroundTasks
) -> SearchResponse:
    try:
        result = execute_search(payload, request)
    except Exception:
        if payload.page == 1 and payload.record_history:
            record_event(
                request.app.state.engine,
                category="search",
                action="search",
                description=f"{payload.mode.title()} search failed",
                status="failed",
                search_query=payload.query,
                details={"mode": payload.mode},
            )
        raise
    if payload.page == 1 and payload.record_history:
        record_event(
            request.app.state.engine,
            category="search",
            action="search",
            description=f"{payload.mode.title()} search",
            status="success",
            search_query=payload.query,
            details={
                "mode": payload.mode,
                "result_count": result.total,
                "duration_ms": round(result.took_ms, 1),
                "formats": payload.formats,
                "from_date": str(payload.from_date) if payload.from_date else None,
                "to_date": str(payload.to_date) if payload.to_date else None,
            },
        )
        tasks.add_task(
            record_history,
            request.app.state.engine,
            payload.execution_id or uuid4(),
            payload.query,
            payload.mode,
            result.total,
            result.took_ms,
            payload.formats,
            payload.from_date,
            payload.to_date,
        )
    return result
