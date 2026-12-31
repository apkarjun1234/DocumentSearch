from app.search.routes import fuse, keyword_query


def test_quoted_keyword_query_requires_phrase():
    query = keyword_query('"recovery objective"')
    assert query["multi_match"]["type"] == "phrase"
    assert query["multi_match"]["query"] == "recovery objective"


def test_unquoted_keyword_query_retains_phrase_boost():
    should = keyword_query("recovery objective")["bool"]["should"]
    assert len(should) == 2
    assert should[1]["multi_match"]["type"] == "phrase"


def test_rrf_combines_ranks_and_breaks_ties_by_id():
    hits = fuse([[{"_id": "b"}, {"_id": "a"}], [{"_id": "a"}, {"_id": "b"}]])
    assert [hit["_id"] for hit in hits] == ["a", "b"]
    assert hits[0]["_score"] == hits[1]["_score"]


def test_reranking_orders_only_bounded_candidates(monkeypatch):
    from app.search import rerank as module

    class FakeReranker:
        def predict(self, pairs, **_kwargs):
            assert pairs == [("query", "first"), ("query", "second")]
            return [0.1, 0.9]

    monkeypatch.setattr(module, "reranker", lambda: FakeReranker())
    hits = [
        {"_id": text, "_source": {"text": text}}
        for text in ("first", "second", "third")
    ]
    assert [hit["_id"] for hit in module.rerank("query", hits, 2)] == [
        "second", "first", "third"
    ]


def test_empty_reranking_does_not_load_model(monkeypatch):
    from app.search import rerank as module

    def unexpected_load():
        raise AssertionError("No reranker should load for an empty result")

    monkeypatch.setattr(module, "reranker", unexpected_load)
    assert module.rerank("query", [], 10) == []


def test_embedding_prefers_local_cache_and_falls_back_on_cache_miss(monkeypatch):
    import sys
    from types import SimpleNamespace

    from app.documents import chunks

    calls = []
    instance = object()

    def loader(*_args, **kwargs):
        calls.append(kwargs)
        if kwargs.get("local_files_only"):
            raise OSError("Not cached")
        return instance

    monkeypatch.setitem(sys.modules, "sentence_transformers", SimpleNamespace(
        SentenceTransformer=loader
    ))
    chunks._load_embedding_model.cache_clear()
    try:
        assert chunks._load_embedding_model() is instance
        assert calls[0]["local_files_only"] is True
        assert not calls[1].get("local_files_only", False)
    finally:
        chunks._load_embedding_model.cache_clear()


def test_embedding_initialization_is_shared_between_threads(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from functools import cache
    from time import sleep

    from app.documents import chunks

    calls = []
    instance = object()

    @cache
    def load():
        calls.append(1)
        sleep(0.05)
        return instance

    monkeypatch.setattr(chunks, "_load_embedding_model", load)
    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(lambda _: chunks.embedding_model(), range(8)))
    assert calls == [1]
    assert all(result is instance for result in results)


def test_search_filters_eligibility_by_ready_status_format_and_date_range(monkeypatch):
    from datetime import UTC, datetime
    from types import SimpleNamespace
    from uuid import uuid4

    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from sqlalchemy.pool import StaticPool

    from app.db import Base
    from app.documents.model import Document
    from app.search.routes import router

    class FakeIndices:
        def exists(self, index):
            return True

    class FakeClient:
        def __init__(self):
            self.bodies = []
            self.hits = []
            self.indices = FakeIndices()

        def search(self, *, index, body):
            self.bodies.append(body)
            return {"hits": {"hits": self.hits}}

    class FakeModel:
        max_seq_length = 512
        tokenizer = staticmethod(lambda *_args, **_kwargs: {"input_ids": [1, 2]})

        @staticmethod
        def encode(*_args, **_kwargs):
            return SimpleNamespace(tolist=lambda: [0.1, 0.2])

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    ready_pdf, ready_txt, ready_later, failed_pdf = uuid4(), uuid4(), uuid4(), uuid4()
    with Session(engine) as session:
        session.add_all([
            Document(
                id=ready_pdf, name="ready.pdf", format="pdf", size=1,
                sha256="a", status="ready",
                created_at=datetime(2026, 12, 10, 0, 0, tzinfo=UTC),
            ),
            Document(
                id=ready_txt, name="ready.txt", format="txt", size=1,
                sha256="b", status="ready",
                created_at=datetime(2026, 12, 10, 23, 59, 59, tzinfo=UTC),
            ),
            Document(
                id=failed_pdf, name="failed.pdf", format="pdf", size=1,
                sha256="c", status="failed",
                created_at=datetime(2026, 12, 10, 12, 0, tzinfo=UTC),
            ),
            Document(
                id=ready_later, name="later.pdf", format="pdf", size=1,
                sha256="d", status="ready",
                created_at=datetime(2026, 12, 11, 0, 0, tzinfo=UTC),
            ),
        ])
        session.commit()

    client_stub = FakeClient()
    from app.search import routes as search_routes

    monkeypatch.setattr(search_routes, "embedding_model", lambda: FakeModel())
    app = FastAPI()
    app.include_router(router)
    app.state.engine = engine
    app.state.embedding_status = "ready"
    app.state.search_client = client_stub
    app.state.settings = SimpleNamespace(
        opensearch_documents_index="test",
        search_candidate_limit=10,
        search_semantic_min_score=0.7,
        search_rerank_enabled=False,
    )
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client_stub.indices.exists = lambda index: False
        missing = client.post(
            "/api/v1/search", json={"query": "test", "mode": "keyword"}
        )
        assert missing.status_code == 503
        assert missing.json()["detail"]["code"] == "index_missing"
        empty = client.post(
            "/api/v1/search",
            json={"query": "test", "mode": "keyword", "from_date": "2030-01-01"},
        )
        assert empty.status_code == 200 and empty.json()["total"] == 0
        client_stub.indices.exists = lambda index: True
        for mode in ("keyword", "semantic", "hybrid"):
            client_stub.bodies.clear()
            response = client.post(
                "/api/v1/search",
                json={
                    "query": "test",
                    "mode": mode,
                    "formats": ["pdf"],
                    "from_date": "2026-12-10",
                    "to_date": "2026-12-10",
                },
            )
            assert response.status_code == 200
            # All retrieval paths receive the exact same PostgreSQL-derived
            # eligibility set; the date boundary includes the full selected day.
            expected_eligibility = {"terms": {"document_id": [str(ready_pdf)]}}
            assert len(client_stub.bodies) == (2 if mode == "hybrid" else 1)
            for body in client_stub.bodies:
                if mode in ("keyword", "hybrid") and "bool" in body["query"]:
                    eligibility = body["query"]["bool"]["filter"][0]
                else:
                    eligibility = body["query"]["knn"]["embedding"]["filter"]
                assert eligibility == expected_eligibility

        # To Date alone includes the last second of the selected calendar day.
        client_stub.bodies.clear()
        response = client.post(
            "/api/v1/search",
            json={"query": "test", "mode": "keyword", "to_date": "2026-12-10"},
        )
        assert response.status_code == 200
        eligibility = client_stub.bodies[0]["query"]["bool"]["filter"][0]
        assert set(eligibility["terms"]["document_id"]) == {
            str(ready_pdf), str(ready_txt)
        }

        # Empty dates keep every Ready document eligible.
        client_stub.bodies.clear()
        response = client.post(
            "/api/v1/search", json={"query": "test", "mode": "keyword"}
        )
        assert response.status_code == 200
        eligibility = client_stub.bodies[0]["query"]["bool"]["filter"][0]
        assert set(eligibility["terms"]["document_id"]) == {
            str(ready_pdf), str(ready_txt), str(ready_later)
        }

        # Final PostgreSQL revalidation rejects a stale/out-of-range indexed hit
        # even if an OpenSearch implementation returned it unexpectedly.
        client_stub.hits = [{
            "_id": str(ready_later),
            "_score": 1.0,
            "_source": {
                "document_id": str(ready_later),
                "chunk_id": f"{ready_later}:0",
                "text": "test content",
            },
        }]
        for mode in ("keyword", "semantic", "hybrid"):
            client_stub.bodies.clear()
            response = client.post(
                "/api/v1/search",
                json={
                    "query": "test",
                    "mode": mode,
                    "to_date": "2026-12-10",
                },
            )
            assert response.status_code == 200
            assert response.json()["total"] == 0
            for body in client_stub.bodies:
                if mode in ("keyword", "hybrid") and "bool" in body["query"]:
                    eligibility = body["query"]["bool"]["filter"][0]
                else:
                    eligibility = body["query"]["knn"]["embedding"]["filter"]
                assert set(eligibility["terms"]["document_id"]) == {
                    str(ready_pdf), str(ready_txt)
                }

        # A later page retains the same date-constrained candidate filter.
        client_stub.hits = []
        client_stub.bodies.clear()
        response = client.post(
            "/api/v1/search",
            json={
                "query": "test",
                "mode": "keyword",
                "to_date": "2026-12-10",
                "page": 2,
                "page_size": 1,
            },
        )
        assert response.status_code == 200
        eligibility = client_stub.bodies[0]["query"]["bool"]["filter"][0]
        assert set(eligibility["terms"]["document_id"]) == {
            str(ready_pdf), str(ready_txt)
        }

        # From Date alone includes its boundary and every later date.
        client_stub.bodies.clear()
        response = client.post(
            "/api/v1/search",
            json={"query": "test", "mode": "keyword", "from_date": "2026-12-10"},
        )
        assert response.status_code == 200
        eligibility = client_stub.bodies[0]["query"]["bool"]["filter"][0]
        assert set(eligibility["terms"]["document_id"]) == {
            str(ready_pdf), str(ready_txt), str(ready_later)
        }

        # The total is the number of grouped documents among bounded chunk hits,
        # not the total number of documents in the corpus. Pagination stays within it.
        client_stub.hits = [
            {
                "_id": f"{document_id}:{number}",
                "_score": 1.0,
                "_source": {
                    "document_id": str(document_id),
                    "chunk_id": f"{document_id}:{number}",
                    "text": "test content",
                },
            }
            for number, document_id in enumerate(
                [ready_pdf, ready_pdf, ready_txt, ready_later] * 2 +
                [ready_pdf, ready_txt]
            )
        ]
        for mode in ("keyword", "semantic", "hybrid"):
            first = client.post(
                "/api/v1/search",
                json={"query": "test", "mode": mode, "page_size": 1,
                      "record_history": False},
            ).json()
            assert first["total"] == 3
            assert first["results_scope"] == "ranked_candidates"
            assert first["candidate_limit_reached"] is True
            assert first["has_next_page"] is True
            last = client.post(
                "/api/v1/search",
                json={"query": "test", "mode": mode, "page": 3,
                      "page_size": 1, "record_history": False},
            ).json()
            assert len(last["results"]) == 1
            assert last["has_next_page"] is False
            assert (
                last["results"][0]["document_id"]
                != first["results"][0]["document_id"]
            )

        invalid = client.post(
            "/api/v1/search",
            json={"query": "test", "mode": "keyword", "formats": ["exe"]},
        )
        assert invalid.status_code == 422
        invalid_range = client.post(
            "/api/v1/search",
            json={
                "query": "test",
                "mode": "keyword",
                "from_date": "2026-12-11",
                "to_date": "2026-12-10",
            },
        )
        assert invalid_range.status_code == 422
    engine.dispose()


def test_search_can_skip_history_recording_for_automatic_queries():
    from types import SimpleNamespace

    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, func, select
    from sqlalchemy.orm import Session
    from sqlalchemy.pool import StaticPool

    from app.db import Base
    from app.search.history import SearchHistory
    from app.search.routes import router

    class FakeIndices:
        def exists(self, index):
            return False

    class FakeClient:
        def __init__(self):
            self.indices = FakeIndices()

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    app = FastAPI()
    app.include_router(router)
    app.state.engine = engine
    app.state.embedding_status = "ready"
    app.state.search_client = FakeClient()
    app.state.settings = SimpleNamespace(
        opensearch_documents_index="test",
        search_candidate_limit=10,
        search_semantic_min_score=0.7,
        search_rerank_enabled=False,
    )
    with TestClient(app, base_url="http://127.0.0.1") as client:
        payload = {"query": "test", "mode": "keyword", "record_history": False}
        assert client.post("/api/v1/search", json=payload).status_code == 200
        with Session(engine) as session:
            assert session.scalar(
                select(func.count()).select_from(SearchHistory)
            ) == 0
        payload["record_history"] = True
        assert client.post("/api/v1/search", json=payload).status_code == 200
        with Session(engine) as session:
            assert session.scalar(
                select(func.count()).select_from(SearchHistory)
            ) == 1
    engine.dispose()


def test_keyword_search_remains_available_while_model_loads():
    from types import SimpleNamespace

    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.pool import StaticPool

    from app.db import Base
    from app.search.routes import router

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    app = FastAPI()
    app.include_router(router)
    app.state.engine = engine
    app.state.embedding_status = "loading"
    app.state.search_client = object()
    app.state.settings = SimpleNamespace(
        opensearch_documents_index="test", search_candidate_limit=10
    )
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.post(
            "/api/v1/search", json={"query": "test", "mode": "keyword"}
        ).status_code == 200
        response = client.post(
            "/api/v1/search", json={"query": "test", "mode": "semantic"}
        )
        assert response.status_code == 503
        assert response.json()["detail"]["code"] == "model_loading"
    engine.dispose()


def test_date_max_filter_does_not_overflow_and_full_text_is_excluded_from_json():
    from datetime import date

    from app.documents.routes import document_conditions
    from app.search.routes import MatchingChunk, document_date_conditions

    assert document_date_conditions(None, date.max) == []
    doc_conds = document_conditions(None, None, None, None, date.max)
    assert len(doc_conds) == 1

    chunk = MatchingChunk(
        chunk_id="c-1",
        snippet="short snippet",
        full_text="much longer full chunk text",
        score=0.9,
        page_start=1,
        page_end=1,
        char_start=0,
        char_end=27,
    )
    dumped = chunk.model_dump()
    assert "full_text" not in dumped
    assert chunk.full_text == "much longer full chunk text"
