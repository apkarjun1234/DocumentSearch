from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.documents.chunks import Chunk
from app.documents.model import Document
from app.documents.processing import process_one
from app.documents.storage import original


def test_worker_reports_indexed_counts_and_clears_them_when_ready(
    tmp_path, monkeypatch
):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    document_id = uuid4()
    original(tmp_path, document_id, "txt").write_text("sample", encoding="utf-8")
    with Session(engine) as session:
        session.add(Document(id=document_id, name="test.txt", format="txt", size=6,
                             sha256="progress", status="queued"))
        session.commit()
    monkeypatch.setattr("app.documents.processing.extract", lambda *_: ("sample", None))
    monkeypatch.setattr(
        "app.documents.processing.chunks_for",
        lambda *args, **kwargs: iter([Chunk("a"), Chunk("b")]),
    )
    seen = []

    class Index:
        def replace(self, document, chunks, stage, progress):
            for number, _ in enumerate(chunks, 1):
                progress(number)
                with Session(engine) as session:
                    row = session.get(Document, document_id)
                    seen.append((row.indexed_chunks, row.total_chunks))

    settings = SimpleNamespace(storage_dir=tmp_path, document_chunk_size=384,
                               document_chunk_overlap=48)
    assert process_one(engine, settings, Index(), {})
    assert seen == [(1, 2), (2, 2)]
    with Session(engine) as session:
        row = session.get(Document, document_id)
        assert row.status == "ready"
        assert row.indexed_chunks is None and row.total_chunks is None
    engine.dispose()
