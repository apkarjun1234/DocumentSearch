from datetime import UTC, datetime, timedelta
from io import BytesIO
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.documents.model import Document
from app.documents.routes import get_session, router


def test_document_pages_and_legacy_list_exclude_deleting_records():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        for index in range(6):
            session.add(
                Document(
                    id=uuid4(),
                    name=f"{index}.txt",
                    format="txt",
                    size=1,
                    sha256=str(index),
                    status="deleting" if index == 5 else "ready",
                    created_at=datetime(2026, 1, 1, tzinfo=UTC)
                    + timedelta(seconds=index),
                )
            )
        session.commit()

    def session_override():
        with Session(engine) as session:
            yield session

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_session] = session_override
    with TestClient(app, base_url="http://127.0.0.1") as client:
        first = client.get("/api/v1/documents/paged?offset=0&limit=2").json()
        second = client.get("/api/v1/documents/paged?offset=2&limit=2").json()
        last = client.get("/api/v1/documents/paged?offset=4&limit=2").json()
        assert [item["name"] for item in first["items"]] == ["4.txt", "3.txt"]
        assert [item["name"] for item in second["items"]] == ["2.txt", "1.txt"]
        assert [item["name"] for item in last["items"]] == ["0.txt"]
        assert first["total"] == second["total"] == last["total"] == 5
        assert first["has_more"] and second["has_more"] and not last["has_more"]
        assert len(client.get("/api/v1/documents").json()) == 5
        assert client.get("/api/v1/documents/paged?limit=101").status_code == 422
    engine.dispose()


def test_document_paged_filters_by_search_status_and_format():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all(
            [
                Document(
                    id=uuid4(),
                    name="report.pdf",
                    relative_path="reports/report.pdf",
                    format="pdf",
                    size=1,
                    sha256="a",
                    status="ready",
                    created_at=datetime(2026, 1, 1, tzinfo=UTC),
                ),
                Document(
                    id=uuid4(),
                    name="report.txt",
                    relative_path=None,
                    format="txt",
                    size=1,
                    sha256="b",
                    status="ready",
                    created_at=datetime(2026, 1, 2, tzinfo=UTC),
                ),
                Document(
                    id=uuid4(),
                    name="notes.txt",
                    relative_path=None,
                    format="txt",
                    size=1,
                    sha256="c",
                    status="failed",
                    created_at=datetime(2026, 1, 3, tzinfo=UTC),
                ),
                Document(
                    id=uuid4(),
                    name="hidden.pdf",
                    relative_path=None,
                    format="pdf",
                    size=1,
                    sha256="d",
                    status="deleting",
                    created_at=datetime(2026, 1, 4, tzinfo=UTC),
                ),
            ]
        )
        session.commit()

    def session_override():
        with Session(engine) as session:
            yield session

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_session] = session_override
    with TestClient(app, base_url="http://127.0.0.1") as client:

        def names(query: str) -> list[str]:
            response = client.get(f"/api/v1/documents/paged?{query}")
            assert response.status_code == 200
            return [item["name"] for item in response.json()["items"]]

        assert names("search=report") == ["report.txt", "report.pdf"]
        assert names("search=reports") == ["report.pdf"]
        assert names("status=ready") == ["report.txt", "report.pdf"]
        assert names("status=failed") == ["notes.txt"]
        assert names("formats=pdf") == ["report.pdf"]
        assert names("search=report&formats=txt&status=ready") == ["report.txt"]
        assert names("search=hidden") == []
        for query in ("status=unknown", "formats=exe"):
            response = client.get(f"/api/v1/documents/paged?{query}")
            assert response.status_code == 422
            assert response.json()["detail"]["code"] == "invalid_filter"
    engine.dispose()


def test_date_range_filters_and_exports_cover_all_matching_documents():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        documents = [
            Document(
                id=uuid4(),
                name="report-before.txt",
                format="txt",
                size=11,
                sha256="before",
                status="ready",
                created_at=datetime(2026, 4, 30, 23, 59, tzinfo=UTC),
            ),
            *[
                Document(
                    id=uuid4(),
                    name=f"report-{day:02}.txt",
                    format="txt",
                    size=day,
                    sha256=f"may-{day}",
                    status="ready",
                    created_at=datetime(2026, 5, day, 12, tzinfo=UTC),
                )
                for day in range(1, 26)
            ],
            Document(
                id=uuid4(),
                name="report-after.txt",
                format="txt",
                size=30,
                sha256="after",
                status="ready",
                created_at=datetime(2026, 6, 1, 0, 0, tzinfo=UTC),
            ),
            Document(
                id=uuid4(),
                name="hidden-report.txt",
                format="txt",
                size=1,
                sha256="hidden",
                status="deleting",
                created_at=datetime(2026, 5, 15, tzinfo=UTC),
            ),
        ]
        session.add_all(documents)
        session.commit()

    def session_override():
        with Session(engine) as session:
            yield session

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_session] = session_override
    with TestClient(app, base_url="http://127.0.0.1") as client:
        base = "/api/v1/documents/paged?"
        from_only = client.get(base + "from_date=2026-05-01&limit=100").json()
        to_only = client.get(base + "to_date=2026-05-31&limit=100").json()
        both = client.get(
            base + "from_date=2026-05-01&to_date=2026-05-31&limit=20"
        ).json()
        second_page = client.get(
            base + "from_date=2026-05-01&to_date=2026-05-31&limit=20&offset=20"
        ).json()
        combined = client.get(
            base
            + "search=report&formats=txt&status=ready&from_date=2026-05-01"
            + "&to_date=2026-05-31&limit=100"
        ).json()
        invalid = client.get(base + "from_date=2026-06-01&to_date=2026-05-01")
        excel = client.get(
            "/api/v1/documents/export.xlsx?search=report&formats=txt&status=ready&from_date=2026-05-01&to_date=2026-05-31"
        )
        pdf = client.get(
            "/api/v1/documents/export.pdf?search=report&formats=txt&status=ready&from_date=2026-05-01&to_date=2026-05-31"
        )

    assert from_only["total"] == 26
    assert to_only["total"] == 26
    assert both["total"] == combined["total"] == 25
    assert len(both["items"]) == 20 and len(second_page["items"]) == 5
    assert invalid.status_code == 422
    assert invalid.json()["detail"]["code"] == "invalid_date_range"
    assert excel.status_code == 200
    workbook = load_workbook(BytesIO(excel.content), read_only=True, data_only=True)
    sheet = workbook["Documents"]
    rows = list(sheet.iter_rows(values_only=True))
    assert rows[0][:5] == (
        "Document Name",
        "Document Type",
        "Date Created",
        "File Size (bytes)",
        "Status",
    )
    assert len(rows) == 26
    assert rows[1][0] == "report-25.txt"
    assert isinstance(rows[1][2], datetime)
    workbook.close()
    assert pdf.status_code == 200
    assert pdf.headers["content-type"].startswith("application/pdf")
    assert pdf.content.startswith(b"%PDF-") and pdf.content.endswith(b"%%EOF\n")
    engine.dispose()
