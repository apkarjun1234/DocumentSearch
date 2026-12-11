from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Annotated, BinaryIO
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import Settings
from app.documents.formats import FORMATS, get_format
from app.documents.http import DocumentRoute, error
from app.documents.model import Document, ProcessingStage
from app.documents.storage import (
    DocumentTooLarge,
    InvalidDocument,
    filename_parts,
    is_regular_file,
    original,
    preview_text,
    stage,
    validate_relative_path,
)

router = APIRouter(prefix="/api/v1", tags=["documents"], route_class=DocumentRoute)

DOCUMENT_STATUSES = frozenset({"queued", "processing", "ready", "failed"})
DOCUMENT_FORMATS = frozenset(fmt.name for fmt in FORMATS)


def contains_pattern(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def clean_filters(
    values: list[str] | None, allowed: frozenset[str], label: str
) -> list[str] | None:
    if not values:
        return None
    cleaned = [value.strip().lower() for value in values if value.strip()]
    unsupported = sorted(set(cleaned) - allowed)
    if unsupported:
        raise error(
            422,
            "invalid_filter",
            f"Unsupported {label} filter: {', '.join(unsupported)}.",
        )
    return cleaned or None


class DocumentView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    relative_path: str | None
    format: str
    size: int
    status: str
    processing_stage: ProcessingStage | None = None
    error: str | None
    created_at: datetime


class DocumentPage(BaseModel):
    items: list[DocumentView]
    total: int
    offset: int
    has_more: bool


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine, expire_on_commit=False) as session:
        yield session


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


DbSession = Annotated[Session, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def save_document(
    session: Session,
    settings: Settings,
    source: BinaryIO,
    filename: str,
    relative_path: str | None,
) -> Document | None:
    name, kind = filename_parts(filename)
    if relative_path is not None:
        relative_path = validate_relative_path(relative_path, name)
    document_id = uuid4()
    root = settings.storage_dir
    staged = root / f"{document_id}.part"
    try:
        digest, size = stage(source, staged, kind, settings.max_document_bytes)
        with session.begin():
            saved = session.scalar(
                insert(Document)
                .values(
                    id=document_id,
                    name=name,
                    relative_path=relative_path,
                    format=kind,
                    size=size,
                    sha256=digest,
                    status="queued",
                )
                .on_conflict_do_nothing(index_elements=[Document.sha256])
                .returning(Document)
            )
            if saved is not None:
                staged.replace(original(root, document_id, kind))
        return saved
    finally:
        staged.unlink(missing_ok=True)


def find_document(
    session: Session, document_id: UUID, *, lock: bool = False
) -> Document:
    stmt = select(Document).where(
        Document.id == document_id, Document.status != "deleting"
    )
    document = session.scalar(stmt.with_for_update() if lock else stmt)
    if document is None:
        raise error(404, "document_not_found", "Document not found.")
    return document


@router.post("/documents", response_model=DocumentView, status_code=202)
def upload(
    file: UploadFile,
    session: DbSession,
    settings: AppSettings,
    relative_path: Annotated[str | None, Form()] = None,
) -> Document:
    try:
        document = save_document(
            session, settings, file.file, file.filename or "", relative_path
        )
    except DocumentTooLarge as exc:
        raise error(413, "document_too_large", str(exc)) from exc
    except InvalidDocument as exc:
        raise error(422, "invalid_document", str(exc)) from exc
    except OSError as exc:
        raise error(
            503, "storage_unavailable", "Document storage is unavailable."
        ) from exc
    if document is None:
        raise error(
            409, "duplicate_document", "This document is already in the library."
        )
    return document


@router.get("/documents", response_model=list[DocumentView])
def list_documents(session: DbSession) -> list[Document]:
    return list(
        session.scalars(
            select(Document)
            .where(Document.status != "deleting")
            .order_by(Document.created_at.desc(), Document.id)
        )
    )


@router.get("/documents/paged", response_model=DocumentPage)
def list_documents_paged(
    session: DbSession,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    search: Annotated[str | None, Query(max_length=255)] = None,
    status: Annotated[list[str] | None, Query()] = None,
    formats: Annotated[list[str] | None, Query()] = None,
) -> DocumentPage:
    conditions = [Document.status != "deleting"]
    if search and search.strip():
        pattern = contains_pattern(search.strip())
        conditions.append(
            or_(
                Document.name.ilike(pattern, escape="\\"),
                Document.relative_path.ilike(pattern, escape="\\"),
            )
        )
    statuses = clean_filters(status, DOCUMENT_STATUSES, "status")
    if statuses:
        conditions.append(Document.status.in_(statuses))
    document_formats = clean_filters(formats, DOCUMENT_FORMATS, "format")
    if document_formats:
        conditions.append(Document.format.in_(document_formats))
    total = (
        session.scalar(
            select(func.count()).select_from(Document).where(*conditions)
        )
        or 0
    )
    documents = list(session.scalars(
        select(Document).where(*conditions)
        .order_by(Document.created_at.desc(), Document.id)
        .offset(offset).limit(limit)
    ))
    return DocumentPage(
        items=[DocumentView.model_validate(document) for document in documents],
        total=total, offset=offset, has_more=offset + len(documents) < total,
    )


@router.get("/documents/{document_id}", response_model=DocumentView)
def document_details(document_id: UUID, session: DbSession) -> Document:
    return find_document(session, document_id)


@router.get("/documents/{document_id}/preview")
def preview(
    document_id: UUID, session: DbSession, settings: AppSettings
) -> FileResponse:
    document = find_document(session, document_id)
    if document.status != "ready":
        raise error(409, "preview_unavailable", "The document preview is not ready.")
    is_pdf = document.format == "pdf"
    path = (
        original(settings.storage_dir, document.id, document.format)
        if is_pdf
        else preview_text(settings.storage_dir, document.id)
    )
    if not is_regular_file(path):
        raise error(404, "file_not_found", "The preview file is missing.")
    return FileResponse(
        path,
        media_type="application/pdf" if is_pdf else "text/plain; charset=utf-8",
        filename=document.name if is_pdf else f"{Path(document.name).stem}.txt",
        content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.get("/documents/{document_id}/download")
def download(
    document_id: UUID, session: DbSession, settings: AppSettings
) -> FileResponse:
    document = find_document(session, document_id)
    path = original(settings.storage_dir, document.id, document.format)
    if not is_regular_file(path):
        raise error(404, "file_not_found", "The original file is missing.")
    fmt = get_format(document.format)
    return FileResponse(
        path,
        media_type=fmt.media_type if fmt else "application/octet-stream",
        filename=document.name,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.delete("/documents/{document_id}", status_code=204)
def delete(document_id: UUID, session: DbSession) -> None:
    with session.begin():
        document = session.get(Document, document_id, with_for_update=True)
        if document is not None:
            document.status = "deleting"
            document.processing_stage = None
            document.error = None


@router.post(
    "/documents/{document_id}/retry", response_model=DocumentView, status_code=202
)
def retry(document_id: UUID, session: DbSession) -> Document:
    with session.begin():
        document = find_document(session, document_id, lock=True)
        if document.status != "failed":
            raise error(
                409, "retry_unavailable", "Only failed documents can be retried."
            )
        document.status = "queued"
        document.processing_stage = None
        document.error = None
    return document
