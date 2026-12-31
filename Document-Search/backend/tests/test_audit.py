from datetime import UTC, datetime
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.audit.model import AuditEvent
from app.audit.routes import router
from app.audit.service import write_event
from app.db import Base


def setup_app():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    app = FastAPI()
    app.state.engine = engine
    app.include_router(router)
    return engine, TestClient(app, base_url="http://127.0.0.1")


def test_filters_pagination_summary_and_csv_formula_protection():
    engine, client = setup_app()
    for category, action, status, name in [
        ("document", "upload", "success", "=malicious.xlsx"),
        ("document", "download", "success", "policy.pdf"),
        ("search", "search", "failed", None),
    ]:
        write_event(
            engine,
            category=category,
            action=action,
            status=status,
            description="Activity",
            document_name=name,
            details={},
            created_at=datetime(2026, 1, 2, tzinfo=UTC),
        )
    with client:
        page = client.get(
            "/api/v1/audit-logs", params={"category": "document", "page_size": 1}
        ).json()
        assert page["total"] == 2 and len(page["items"]) == 1
        assert (
            client.get("/api/v1/audit-logs", params={"status": "failed"}).json()[
                "total"
            ]
            == 1
        )
        assert (
            client.get("/api/v1/audit-logs", params={"document_name": "policy"}).json()[
                "total"
            ]
            == 1
        )
        summary = client.get(
            "/api/v1/audit-logs/summary",
            params={"from_date": "2026-01-02", "to_date": "2026-01-02"},
        ).json()
        assert (
            summary["total"] == 3 and summary["uploads"] == 1 and summary["failed"] == 1
        )
        assert (
            client.get(
                "/api/v1/audit-logs/summary", params={"from_date": "2026-01-03"}
            ).json()["total"]
            == 0
        )
        assert (
            client.get(
                "/api/v1/audit-logs",
                params={"from_date": "2026-01-04", "to_date": "2026-01-03"},
            ).status_code
            == 422
        )
        exported = client.get(
            "/api/v1/audit-logs/export.csv", params={"action": "upload"}
        ).text
        assert "'=malicious.xlsx" in exported and "policy.pdf" not in exported
        assert "Date and time (UTC),Category,Activity,Status" in exported
        assert "document_id" not in exported and "Additional details" not in exported
        assert (
            client.get(f"/api/v1/audit-logs/{page['items'][0]['id']}").status_code
            == 200
        )
        assert client.get(f"/api/v1/audit-logs/{uuid4()}").status_code == 404
    engine.dispose()


def test_event_snapshot_survives_document_deletion_and_write_failure_is_nonfatal():
    engine, _client = setup_app()
    doc_id = uuid4()
    write_event(
        engine,
        category="document",
        action="delete",
        status="success",
        description="Deleted",
        document_id=doc_id,
        document_name="old.pdf",
        details={},
    )
    with Session(engine) as session:
        saved = session.scalar(select(AuditEvent))
        assert saved.document_id == doc_id and saved.document_name == "old.pdf"
    with engine.begin() as connection:
        AuditEvent.__table__.drop(connection)
    write_event(
        engine,
        category="document",
        action="upload",
        status="success",
        description="Uploaded",
        details={},
    )
    engine.dispose()


def test_search_records_success_and_failure_without_internal_retrieval(monkeypatch):
    from types import SimpleNamespace

    from fastapi import BackgroundTasks, HTTPException

    from app.search.routes import SearchRequest, SearchResponse, search

    engine, _ = setup_app()
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(engine=engine)))
    monkeypatch.setattr(
        "app.search.routes.execute_search",
        lambda payload, request: SearchResponse(
            results=[], total=0, page=1, page_size=10, took_ms=12.0, candidate_limit=10
        ),
    )
    search(SearchRequest(query="privacy", mode="hybrid"), request, BackgroundTasks())
    search(
        SearchRequest(query="internal", mode="hybrid", record_history=False),
        request,
        BackgroundTasks(),
    )

    def fail(*args):
        raise HTTPException(status_code=503, detail="unavailable")

    monkeypatch.setattr("app.search.routes.execute_search", fail)
    try:
        search(
            SearchRequest(query="security", mode="keyword"), request, BackgroundTasks()
        )
    except HTTPException:
        pass
    with Session(engine) as session:
        rows = session.scalars(select(AuditEvent).order_by(AuditEvent.created_at)).all()
        by_query = {row.search_query: row for row in rows}
        assert set(by_query) == {"privacy", "security"}
        assert by_query["privacy"].status == "success"
        assert by_query["security"].status == "failed"
        assert by_query["privacy"].details["mode"] == "hybrid"
        assert by_query["privacy"].details["result_count"] == 0
    engine.dispose()


def test_preview_download_and_delete_capture_real_actions(tmp_path):
    from types import SimpleNamespace

    from app.documents.model import Document
    from app.documents.routes import router as document_router
    from app.documents.storage import original, preview_text

    engine, _ = setup_app()
    doc_id = uuid4()
    with Session(engine) as session, session.begin():
        session.add(
            Document(
                id=doc_id,
                name="policy.txt",
                format="txt",
                sha256="a" * 64,
                size=4,
                status="ready",
            )
        )
    original(tmp_path, doc_id, "txt").write_text("data")
    preview_text(tmp_path, doc_id).write_text("preview")
    app = FastAPI()
    app.state.engine = engine
    app.state.settings = SimpleNamespace(storage_dir=tmp_path, max_document_bytes=1024)
    app.include_router(document_router)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/api/v1/documents").status_code == 200
        with Session(engine) as session:
            assert session.scalars(select(AuditEvent)).all() == []
        assert client.get(f"/api/v1/documents/{doc_id}/preview").status_code == 200
        assert client.get(f"/api/v1/documents/{doc_id}/download").status_code == 200
        original(tmp_path, doc_id, "txt").unlink()
        assert client.get(f"/api/v1/documents/{doc_id}/download").status_code == 404
        assert client.delete(f"/api/v1/documents/{doc_id}").status_code == 204
    with Session(engine) as session:
        rows = session.scalars(select(AuditEvent)).all()
        assert sorted((row.action, row.status) for row in rows) == [
            ("delete", "success"),
            ("download", "failed"),
            ("download", "success"),
            ("preview", "success"),
        ]
        assert all(
            row.document_name == "policy.txt" for row in rows if row.status == "success"
        )
    engine.dispose()


def test_chat_events_capture_lifecycle_without_message_contents():
    import asyncio
    from types import SimpleNamespace

    from app.chat.routes import router as chat_router

    engine, _ = setup_app()
    app = FastAPI()
    app.state.engine = engine
    app.state.settings = SimpleNamespace(
        ai_chat_enabled=True,
        ollama_model="local",
        chat_history_max_messages=10,
        chat_history_max_chars=4000,
        rag_top_k=4,
        rag_max_context_chars=8000,
    )
    app.state.chat_locks = {}
    app.state.chat_generations = {}
    app.state.chat_semaphore = asyncio.Semaphore(1)
    app.state.ollama = object()
    app.include_router(chat_router)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        conversation_id = client.post("/api/v1/chat/conversations", json={}).json()[
            "id"
        ]
        response = client.post(
            f"/api/v1/chat/conversations/{conversation_id}/messages",
            json={"content": "Hello"},
        )
        assert "event: completed" in response.text
        assert (
            client.delete(f"/api/v1/chat/conversations/{conversation_id}").status_code
            == 204
        )
    with Session(engine) as session:
        rows = session.scalars(select(AuditEvent)).all()
        assert {row.action for row in rows} == {
            "conversation_created",
            "message_submitted",
            "response_generated",
            "conversation_deleted",
        }
        assert all("Hello" not in str(row.details) for row in rows)
    engine.dispose()
