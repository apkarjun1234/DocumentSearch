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
