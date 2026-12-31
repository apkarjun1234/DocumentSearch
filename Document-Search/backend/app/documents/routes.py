from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta
from html import escape
from io import BytesIO
from pathlib import Path
from tempfile import SpooledTemporaryFile
from typing import Annotated, BinaryIO
from uuid import UUID, uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import APIRouter, Depends, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.audit.service import record_event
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


def document_conditions(
    search: str | None,
    status: list[str] | None,
    formats: list[str] | None,
    from_date: date | None,
    to_date: date | None,
):
    if from_date and to_date and from_date > to_date:
        raise error(
            422, "invalid_date_range", "From Date must not be later than To Date."
        )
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
    if from_date:
        conditions.append(
            Document.created_at >= datetime.combine(from_date, time.min, tzinfo=UTC)
        )
    if to_date and to_date < date.max:
        conditions.append(
            Document.created_at
            < datetime.combine(to_date + timedelta(days=1), time.min, tzinfo=UTC)
        )
    return conditions


def filtered_document_statement(
    search: str | None,
    status: list[str] | None,
    formats: list[str] | None,
    from_date: date | None,
    to_date: date | None,
):
    return select(Document).where(
        *document_conditions(search, status, formats, from_date, to_date)
    )


def export_parameters(
    search: str | None,
    status: list[str] | None,
    formats: list[str] | None,
    from_date: date | None,
    to_date: date | None,
) -> dict[str, object]:
    return {
        "search": search,
        "status": status,
        "formats": formats,
        "from_date": from_date,
        "to_date": to_date,
    }


class DocumentView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    relative_path: str | None
    format: str
    size: int
    status: str
    processing_stage: ProcessingStage | None = None
    indexed_chunks: int | None = None
    total_chunks: int | None = None
    error: str | None
    created_at: datetime


class DocumentPage(BaseModel):
    items: list[DocumentView]
    total: int
    offset: int
    has_more: bool


class DocumentBundleRequest(BaseModel):
    document_ids: list[UUID] = Field(min_length=1, max_length=1000)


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
        record_event(
            session.get_bind(),
            category="document",
            action="import" if relative_path is not None else "upload",
            description="Document upload failed",
            status="failed",
            document_name=Path(file.filename or "").name,
            details={"reason": "file too large"},
        )
        raise error(413, "document_too_large", str(exc)) from exc
    except InvalidDocument as exc:
        record_event(
            session.get_bind(),
            category="document",
            action="import" if relative_path is not None else "upload",
            description="Document upload failed",
            status="failed",
            document_name=Path(file.filename or "").name,
            details={"reason": "invalid document"},
        )
        raise error(422, "invalid_document", str(exc)) from exc
    except OSError as exc:
        record_event(
            session.get_bind(),
            category="document",
            action="import" if relative_path is not None else "upload",
            description="Document upload failed",
            status="failed",
            document_name=Path(file.filename or "").name,
            details={"reason": "storage unavailable"},
        )
        raise error(
            503, "storage_unavailable", "Document storage is unavailable."
        ) from exc
    if document is None:
        record_event(
            session.get_bind(),
            category="document",
            action="import" if relative_path is not None else "upload",
            description="Duplicate document skipped",
            status="skipped",
            document_name=Path(file.filename or "").name,
            details={"reason": "duplicate"},
        )
        raise error(
            409, "duplicate_document", "This document is already in the library."
        )
    record_event(
        session.get_bind(),
        category="document",
        action="import" if relative_path is not None else "upload",
        description="Document imported"
        if relative_path is not None
        else "Document uploaded",
        status="success",
        document_id=document.id,
        document_name=document.name,
        details={"format": document.format},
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
    from_date: date | None = None,
    to_date: date | None = None,
) -> DocumentPage:
    conditions = document_conditions(search, status, formats, from_date, to_date)
    total = (
        session.scalar(select(func.count()).select_from(Document).where(*conditions))
        or 0
    )
    documents = list(
        session.scalars(
            select(Document)
            .where(*conditions)
            .order_by(Document.created_at.desc(), Document.id)
            .offset(offset)
            .limit(limit)
        )
    )
    return DocumentPage(
        items=[DocumentView.model_validate(document) for document in documents],
        total=total,
        offset=offset,
        has_more=offset + len(documents) < total,
    )


def get_export_documents(session: Session, **filters: object) -> list[Document]:
    statement = filtered_document_statement(**filters).order_by(
        Document.created_at.desc(), Document.id
    )
    return list(session.scalars(statement))


@router.get("/documents/export.xlsx")
def export_documents_excel(
    session: DbSession,
    search: Annotated[str | None, Query(max_length=255)] = None,
    status: Annotated[list[str] | None, Query()] = None,
    formats: Annotated[list[str] | None, Query()] = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> StreamingResponse:
    import xlsxwriter

    documents = get_export_documents(
        session,
        **export_parameters(search, status, formats, from_date, to_date),
    )
    output = BytesIO()
    workbook = xlsxwriter.Workbook(output, {"in_memory": True})
    worksheet = workbook.add_worksheet("Documents")
    header = workbook.add_format(
        {"bold": True, "bg_color": "#0B5D3B", "font_color": "#FFFFFF", "border": 0}
    )
    date_format = workbook.add_format({"num_format": "dd mmm yyyy"})
    headers = [
        "Document Name",
        "Document Type",
        "Date Created",
        "File Size (bytes)",
        "Status",
        "Relative Path",
    ]
    for column, label in enumerate(headers):
        worksheet.write(0, column, label, header)
    worksheet.freeze_panes(1, 0)
    worksheet.autofilter(0, 0, len(documents), len(headers) - 1)
    widths = [42, 16, 20, 18, 16, 58]
    for column, width in enumerate(widths):
        worksheet.set_column(column, column, width)
    for row, document in enumerate(documents, start=1):
        created_at = document.created_at
        excel_date = (
            created_at.astimezone(UTC).replace(tzinfo=None)
            if created_at.tzinfo
            else created_at
        )
        worksheet.write_string(row, 0, document.name)
        worksheet.write_string(row, 1, document.format.upper())
        worksheet.write_datetime(row, 2, excel_date, date_format)
        worksheet.write_number(row, 3, document.size)
        worksheet.write_string(row, 4, document.status.title())
        worksheet.write_string(row, 5, document.relative_path or "")
    workbook.close()
    output.seek(0)
    filename = f"DocuVault_Documents_{date.today().isoformat()}.xlsx"
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/documents/export.pdf")
def export_documents_pdf(
    session: DbSession,
    search: Annotated[str | None, Query(max_length=255)] = None,
    status: Annotated[list[str] | None, Query()] = None,
    formats: Annotated[list[str] | None, Query()] = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> StreamingResponse:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import (
        LongTable,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        TableStyle,
    )

    documents = get_export_documents(
        session,
        **export_parameters(search, status, formats, from_date, to_date),
    )
    output = BytesIO()
    report = SimpleDocTemplate(
        output,
        pagesize=landscape(letter),
        rightMargin=0.4 * inch,
        leftMargin=0.4 * inch,
        topMargin=0.45 * inch,
        bottomMargin=0.45 * inch,
        title="DocuVault Documents",
    )
    styles = getSampleStyleSheet()
    styles["Title"].alignment = TA_CENTER
    styles["BodyText"].fontSize = 8
    styles["BodyText"].leading = 10
    applied_range = (
        f"Date range: {from_date.isoformat() if from_date else 'Any'} to "
        f"{to_date.isoformat() if to_date else 'Any'}"
    )
    story = [
        Paragraph("DocuVault Documents", styles["Title"]),
        Paragraph(
            f"Exported {date.today().strftime('%d %b %Y')} · {applied_range}",
            styles["Normal"],
        ),
        Spacer(1, 0.15 * inch),
    ]
    rows = [
        [
            "Document Name",
            "Type",
            "Date Created",
            "File Size",
            "Status",
            "Relative Path",
        ]
    ]
    for document in documents:
        created_at = document.created_at
        created_text = created_at.strftime("%d %b %Y")
        rows.append(
            [
                Paragraph(escape(document.name), styles["BodyText"]),
                document.format.upper(),
                created_text,
                f"{document.size:,} bytes",
                document.status.title(),
                Paragraph(escape(document.relative_path or ""), styles["BodyText"]),
            ]
        )
    table = LongTable(
        rows,
        colWidths=[
            2.2 * inch,
            0.65 * inch,
            1.0 * inch,
            1.0 * inch,
            0.8 * inch,
            3.4 * inch,
        ],
        repeatRows=1,
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B5D3B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D6DED9")),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#F3F7F4")],
                ),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(table)
    report.build(story)
    output.seek(0)
    filename = f"DocuVault_Documents_{date.today().isoformat()}.pdf"
    return StreamingResponse(
        output,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/documents/download-bundle")
def download_bundle(
    payload: DocumentBundleRequest, session: DbSession, settings: AppSettings
) -> StreamingResponse:
    ids = list(dict.fromkeys(payload.document_ids))
    found = {
        document.id: document
        for document in session.scalars(
            select(Document).where(Document.id.in_(ids), Document.status != "deleting")
        )
    }
    if len(found) != len(ids):
        raise error(
            404, "document_not_found", "A selected document is no longer available."
        )
    documents = [found[document_id] for document_id in ids]
    output = SpooledTemporaryFile(max_size=8 * 1024 * 1024, mode="w+b")
    used_names: set[str] = set()
    try:
        with ZipFile(output, "w", compression=ZIP_DEFLATED, allowZip64=True) as archive:
            for document in documents:
                path = original(settings.storage_dir, document.id, document.format)
                if not is_regular_file(path):
                    raise error(
                        404, "file_not_found", "A selected original file is missing."
                    )
                name = (
                    document.name.replace("/", "_")
                    .replace("\\", "_")
                    .replace("\x00", "_")
                )
                if name in ("", ".", ".."):
                    name = str(document.id)
                stem, suffix = Path(name).stem, Path(name).suffix
                candidate, number = name, 2
                while candidate.casefold() in used_names:
                    candidate = f"{stem} ({number}){suffix}"
                    number += 1
                used_names.add(candidate.casefold())
                archive.write(path, candidate)
        output.seek(0)
    except BaseException:
        output.close()
        raise
    for document in documents:
        record_event(
            session.get_bind(),
            category="document",
            action="download",
            description="Document downloaded",
            status="success",
            document_id=document.id,
            document_name=document.name,
            details={"format": document.format, "bundle": True},
        )

    def contents() -> Iterator[bytes]:
        try:
            while chunk := output.read(1024 * 1024):
                yield chunk
        finally:
            output.close()

    return StreamingResponse(
        contents(),
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="DocuVault_Documents.zip"',
            "X-Content-Type-Options": "nosniff",
        },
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
    record_event(
        session.get_bind(),
        category="document",
        action="preview",
        description="Document preview opened",
        status="success",
        document_id=document.id,
        document_name=document.name,
        details={"format": document.format},
    )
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
    record_event(
        session.get_bind(),
        category="document",
        action="download",
        description="Document downloaded",
        status="success",
        document_id=document.id,
        document_name=document.name,
        details={"format": document.format},
    )
    fmt = get_format(document.format)
    return FileResponse(
        path,
        media_type=fmt.media_type if fmt else "application/octet-stream",
        filename=document.name,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.delete("/documents/{document_id}", status_code=204)
def delete(document_id: UUID, session: DbSession) -> None:
    document_name = None
    newly_deleted = False
    with session.begin():
        document = session.get(Document, document_id, with_for_update=True)
        if document is not None:
            newly_deleted = document.status != "deleting"
            document_name = document.name
            document.status = "deleting"
            document.processing_stage = None
            document.indexed_chunks = None
            document.total_chunks = None
            document.error = None
    if newly_deleted:
        record_event(
            session.get_bind(),
            category="document",
            action="delete",
            description="Document deletion requested",
            status="success",
            document_id=document_id,
            document_name=document_name,
            details={},
        )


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
        document.indexed_chunks = None
        document.total_chunks = None
        document.error = None
    return document
