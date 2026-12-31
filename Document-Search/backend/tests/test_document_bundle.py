from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4
from zipfile import ZipFile

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.documents.model import Document
from app.documents.routes import get_session, get_settings, router
from app.documents.storage import original


def test_bundle_contains_selected_originals_and_rejects_missing_files(
    tmp_path, monkeypatch
):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    ids = [uuid4(), uuid4()]
    with Session(engine) as session:
        for index, document_id in enumerate(ids):
            session.add(
                Document(
                    id=document_id,
                    name="same.txt",
                    format="txt",
                    size=1,
                    sha256=str(index),
                    status="ready",
                )
            )
            original(tmp_path, document_id, "txt").write_bytes(f"file {index}".encode())
        session.commit()

    def session_override():
        with Session(engine) as session:
            yield session

    monkeypatch.setattr(
        "app.documents.routes.record_event", lambda *args, **kwargs: None
    )
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_session] = session_override
    app.dependency_overrides[get_settings] = lambda: SimpleNamespace(
        storage_dir=tmp_path
    )
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.post(
            "/api/v1/documents/download-bundle",
            json={"document_ids": [str(ids[0]), str(ids[1]), str(ids[0])]},
        )
        assert response.status_code == 200
        with ZipFile(BytesIO(response.content)) as archive:
            assert archive.namelist() == ["same.txt", "same (2).txt"]
            assert archive.read("same.txt") == b"file 0"
            assert archive.read("same (2).txt") == b"file 1"
        original(tmp_path, ids[1], "txt").unlink()
        assert (
            client.post(
                "/api/v1/documents/download-bundle",
                json={"document_ids": list(map(str, ids))},
            ).status_code
            == 404
        )
        assert (
            client.post(
                "/api/v1/documents/download-bundle",
                json={"document_ids": [str(uuid4())]},
            ).status_code
            == 404
        )
        assert (
            client.post(
                "/api/v1/documents/download-bundle", json={"document_ids": []}
            ).status_code
            == 422
        )
    engine.dispose()
