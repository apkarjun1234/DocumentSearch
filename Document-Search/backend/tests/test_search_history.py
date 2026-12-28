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
                    formats=[],
                    filter_metadata_known=True,
                    identity_key=history.search_identity(
                        "policy_100%", "keyword", [], None, None
                    ),
                    dedupe_key=history.search_identity(
                        "policy_100%", "keyword", [], None, None
                    ),
                    created_at=datetime(2025, 1, 1, tzinfo=UTC),
                ),
                history.SearchHistory(
                    query="policy other",
                    mode="hybrid",
                    result_count=1,
                    took_ms=2,
                    formats=[],
                    filter_metadata_known=True,
                    identity_key=history.search_identity(
                        "policy other", "hybrid", [], None, None
                    ),
                    dedupe_key=history.search_identity(
                        "policy other", "hybrid", [], None, None
                    ),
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


def test_equivalent_search_updates_latest_record_and_keeps_filter_variants(
    history_client,
):
    from datetime import UTC, datetime
    from uuid import UUID

    from sqlalchemy.orm import Session

    client, engine = history_client
    first = client.post(
        "/api/v1/search",
        json={
            "query": "  Leave   Policy ",
            "mode": "hybrid",
            "formats": ["pdf"],
            "from_date": "2026-12-01",
            "to_date": "2026-12-31",
        },
    )
    assert first.status_code == 200
    first_item = client.get("/api/v1/search-history").json()["items"][0]
    first_id = first_item["id"]
    old_time = datetime(2020, 1, 1, tzinfo=UTC)
    with Session(engine) as session, session.begin():
        row = session.get(history.SearchHistory, UUID(first_id))
        row.created_at = old_time

    repeated = client.post(
        "/api/v1/search",
        json={
            "query": "leave policy",
            "mode": "hybrid",
            "formats": ["PDF", "pdf"],
            "from_date": "2026-12-01",
            "to_date": "2026-12-31",
        },
    )
    assert repeated.status_code == 200
    result = client.get("/api/v1/search-history").json()
    assert result["total"] == 1
    item = result["items"][0]
    assert item["id"] == first_id
    assert item["query"] == "leave policy"
    assert item["formats"] == ["pdf"]
    assert item["filter_metadata_known"] is True
    assert item["from_date"] == "2026-12-01"
    assert item["to_date"] == "2026-12-31"
    assert datetime.fromisoformat(item["created_at"].replace("Z", "+00:00")).year > 2020

    variants = [
        {
            "mode": "hybrid",
            "formats": ["pdf"],
            "from_date": "2026-12-02",
            "to_date": "2026-12-31",
        },
        {
            "mode": "hybrid",
            "formats": ["docx"],
            "from_date": "2026-12-01",
            "to_date": "2026-12-31",
        },
        {
            "mode": "keyword",
            "formats": ["pdf"],
            "from_date": "2026-12-01",
            "to_date": "2026-12-31",
        },
        {
            "mode": "semantic",
            "formats": ["pdf"],
            "from_date": "2026-12-01",
            "to_date": "2026-12-31",
        },
    ]
    for variant in variants:
        response = client.post(
            "/api/v1/search",
            json={"query": "leave policy", **variant},
        )
        assert response.status_code == 200
    assert client.get("/api/v1/search-history").json()["total"] == 5


def test_concurrent_equivalent_search_history_writes_are_upserted_once(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from datetime import date

    from sqlalchemy import func, select
    from sqlalchemy.orm import Session

    engine = create_engine(
        f"sqlite:///{tmp_path / 'history.db'}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    Base.metadata.create_all(engine)
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = [
            executor.submit(
                history.record_history,
                engine,
                uuid4(),
                "same query",
                "hybrid",
                index,
                5.0,
                ["txt", "pdf"],
                date(2026, 12, 1),
                date(2026, 12, 31),
            )
            for index in range(16)
        ]
        for future in futures:
            future.result()
    with Session(engine) as session:
        assert (
            session.scalar(select(func.count()).select_from(history.SearchHistory)) == 1
        )
        row = session.scalar(select(history.SearchHistory))
        assert row is not None
        assert row.formats == ["pdf", "txt"]
    engine.dispose()


def test_legacy_equivalent_history_groups_without_deleting_rows(
    history_client,
):
    from datetime import UTC, datetime
    from hashlib import sha256

    from sqlalchemy.orm import Session

    client, engine = history_client
    older_id, latest_id = uuid4(), uuid4()
    identity = history.search_identity("old repeated query", "hybrid", [], None, None)
    with Session(engine) as session, session.begin():
        session.add_all(
            [
                history.SearchHistory(
                    id=older_id,
                    query="Old Repeated Query",
                    mode="hybrid",
                    result_count=2,
                    took_ms=10,
                    formats=[],
                    filter_metadata_known=False,
                    identity_key=identity,
                    dedupe_key=sha256(f"legacy:{older_id}".encode()).hexdigest(),
                    created_at=datetime(2025, 1, 1, tzinfo=UTC),
                ),
                history.SearchHistory(
                    id=latest_id,
                    query="old repeated query",
                    mode="hybrid",
                    result_count=4,
                    took_ms=8,
                    formats=[],
                    filter_metadata_known=False,
                    identity_key=identity,
                    dedupe_key=sha256(f"legacy:{latest_id}".encode()).hexdigest(),
                    created_at=datetime(2025, 1, 2, tzinfo=UTC),
                ),
            ]
        )

    result = client.get("/api/v1/search-history").json()
    assert result["total"] == 1
    assert result["items"][0]["id"] == str(latest_id)
    assert result["items"][0]["result_count"] == 4
    assert result["items"][0]["filter_metadata_known"] is False
    assert result["items"][0]["occurrence_count"] == 2
    with Session(engine) as session:
        assert session.get(history.SearchHistory, older_id) is not None

    assert client.delete(f"/api/v1/search-history/{latest_id}").status_code == 204
    with Session(engine) as session:
        assert session.get(history.SearchHistory, older_id) is None
