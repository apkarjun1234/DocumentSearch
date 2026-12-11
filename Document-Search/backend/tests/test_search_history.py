from uuid import uuid4

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.search import history, routes


@pytest.fixture
def history_client(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    app = FastAPI()
    app.state.engine = engine
    app.include_router(routes.router)
    app.include_router(history.router)

    def fake_search(payload, _request):
        if payload.query == "error":
            raise HTTPException(status_code=503, detail="unavailable")
        return routes.SearchResponse(
            results=[],
            total=0,
            page=payload.page,
            page_size=payload.page_size,
            took_ms=12.5,
            candidate_limit=200,
        )

    monkeypatch.setattr(routes, "execute_search", fake_search)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        yield client, engine
    engine.dispose()


def test_search_recording_retry_pagination_and_modes(history_client):
    client, _engine = history_client
    execution_id = str(uuid4())
    payload = {
        "query": "unique history",
        "mode": "keyword",
        "execution_id": execution_id,
    }
    assert client.post("/api/v1/search", json=payload).status_code == 200
    assert client.post("/api/v1/search", json=payload).status_code == 200
    assert client.post("/api/v1/search", json={**payload, "page": 2}).status_code == 200
    for mode in ("semantic", "hybrid"):
        assert (
            client.post(
                "/api/v1/search",
                json={**payload, "mode": mode, "execution_id": str(uuid4())},
            ).status_code
            == 200
        )
    assert client.post("/api/v1/search", json={"query": " "}).status_code == 422
    assert client.post("/api/v1/search", json={"query": "error"}).status_code == 503
    result = client.get("/api/v1/search-history?page_size=2").json()
    assert result["total"] == 3
    assert len(result["items"]) == 2
    assert all(
        item["query"] == "unique history" and item["result_count"] == 0
        for item in result["items"]
    )
    assert (
        len(client.get("/api/v1/search-history?page=2&page_size=2").json()["items"])
        == 1
    )
    assert client.get("/api/v1/search-history?mode=keyword").json()["total"] == 1
    assert client.get("/api/v1/search-history?query=missing").json()["total"] == 0
    assert (
        client.get(
            "/api/v1/search-history?start_date=2027-01-01&end_date=2026-01-01"
        ).status_code
        == 422
    )


def test_history_delete_clear_and_failure_isolation(history_client):
    client, engine = history_client
    client.post("/api/v1/search", json={"query": "first"})
    entry = client.get("/api/v1/search-history").json()["items"][0]
    assert client.delete(f"/api/v1/search-history/{entry['id']}").status_code == 204
    assert client.delete(f"/api/v1/search-history/{entry['id']}").status_code == 404
    client.post("/api/v1/search", json={"query": "second"})
    assert client.delete("/api/v1/search-history").status_code == 204
    assert client.get("/api/v1/search-history").json()["total"] == 0
    history.SearchHistory.__table__.drop(engine)
    assert client.post("/api/v1/search", json={"query": "third"}).status_code == 200


def test_history_sort_date_and_literal_query_filters(history_client):
    from datetime import UTC, datetime

    from sqlalchemy.orm import Session

    client, engine = history_client
    with Session(engine) as session, session.begin():
        session.add_all(
            [
                history.SearchHistory(
                    query="policy_100%",
                    mode="keyword",
                    result_count=2,
                    took_ms=1,
                    created_at=datetime(2025, 1, 1, tzinfo=UTC),
                ),
                history.SearchHistory(
                    query="policy other",
                    mode="hybrid",
                    result_count=1,
                    took_ms=2,
                    created_at=datetime(2025, 1, 2, tzinfo=UTC),
                ),
            ]
        )
    oldest = client.get("/api/v1/search-history?sort=oldest").json()["items"]
    assert [item["query"] for item in oldest] == ["policy_100%", "policy other"]
    filtered = client.get(
        "/api/v1/search-history",
        params={"start_date": "2025-01-02", "end_date": "2025-01-02"},
    ).json()
    assert [item["query"] for item in filtered["items"]] == ["policy other"]
    literal = client.get("/api/v1/search-history", params={"query": "_100%"}).json()
    assert [item["query"] for item in literal["items"]] == ["policy_100%"]
