from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.dashboard.routes import router
from app.db import Base
from app.documents.model import Document


def test_dashboard_summary_aggregates_repository_metrics_and_recent_documents():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    now = datetime.now(UTC)
    with Session(engine) as session:
        session.add_all(
            [
                Document(
                    id=uuid4(),
                    name="latest.pdf",
                    relative_path="department/teams/latest.pdf",
                    format="pdf",
                    size=150,
                    sha256="latest",
                    status="ready",
                    created_at=now,
                ),
                Document(
                    id=uuid4(),
                    name="guide.docx",
                    relative_path="department/teams/guide.docx",
                    format="docx",
                    size=250,
                    sha256="guide",
                    status="processing",
                    created_at=now - timedelta(days=1),
                ),
                Document(
                    id=uuid4(),
                    name="failed.txt",
                    relative_path=None,
                    format="txt",
                    size=50,
                    sha256="failed",
                    status="failed",
                    created_at=now - timedelta(days=8),
                ),
                Document(
                    id=uuid4(),
                    name="deleting.txt",
                    relative_path=None,
                    format="txt",
                    size=500,
                    sha256="deleting",
                    status="deleting",
                    created_at=now,
                ),
            ]
        )
        session.commit()

    app = FastAPI()
    app.state.engine = engine
    app.include_router(router)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.get("/api/v1/dashboard/summary?days=7")
        monthly_activity = client.get("/api/v1/dashboard/summary?days=30")
        invalid_range = client.get("/api/v1/dashboard/summary?days=14")

    assert response.status_code == 200, response.text
    assert monthly_activity.status_code == 200
    assert len(monthly_activity.json()["upload_activity"]) == 30
    summary = response.json()
    assert summary["total_documents"] == 3
    assert summary["storage_bytes"] == 450
    assert summary["uploaded_today"] == 1
    assert summary["uploaded_this_month"] >= 2
    assert summary["uploaded_last_7_days"] == 2
    assert summary["folder_count"] == 2
    assert summary["processing_count"] == 1
    assert summary["failed_count"] == 1
    assert len(summary["upload_activity"]) == 7
    assert summary["upload_activity"][-1]["count"] == 1
    assert summary["formats"] == [
        {"format": "docx", "count": 1, "size_bytes": 250},
        {"format": "pdf", "count": 1, "size_bytes": 150},
        {"format": "txt", "count": 1, "size_bytes": 50},
    ]
    assert summary["recent_documents"][0]["name"] == "latest.pdf"
    assert summary["largest_documents"][0]["name"] == "guide.docx"
    assert invalid_range.status_code == 422
    engine.dispose()


def test_dashboard_rejects_untrusted_host_and_origin():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    app = FastAPI()
    app.state.engine = engine
    app.include_router(router)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        untrusted_origin = client.get(
            "/api/v1/dashboard/summary",
            headers={"Origin": "https://evil.example"},
        )
    with TestClient(app, base_url="http://untrusted.example") as client:
        untrusted_host = client.get("/api/v1/dashboard/summary")

    assert untrusted_origin.status_code == 403
    assert untrusted_host.status_code == 403
    engine.dispose()
