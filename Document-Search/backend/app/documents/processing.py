from __future__ import annotations

import logging
from functools import cache
from pathlib import Path
from threading import Event
from time import monotonic
from typing import TYPE_CHECKING
from uuid import UUID

from opensearchpy import OpenSearchException
from sqlalchemy import Engine, or_, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.audit.service import record_event
from app.config import Settings
from app.documents.chunks import chunks_for
from app.documents.extraction import extract_structured_text, preview_text_content
from app.documents.formats import get_format
from app.documents.index import DocumentIndex, IndexingError
from app.documents.model import Document, ProcessingStage
from app.documents.storage import (
    InvalidDocument,
    is_regular_file,
    original,
    preview_text,
    remove_abandoned_files,
)

if TYPE_CHECKING:
    from docling.document_converter import DocumentConverter
    from docling_core.types.doc import DoclingDocument

logger = logging.getLogger(__name__)


class DocumentDeleted(Exception):
    pass


@cache
def docling_converter() -> DocumentConverter:
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions
    from docling.document_converter import (
        DocumentConverter,
        ImageFormatOption,
        PdfFormatOption,
    )

    options = PdfPipelineOptions(do_ocr=True, ocr_options=RapidOcrOptions(lang=["en"]))

    return DocumentConverter(
        allowed_formats=[
            InputFormat.PDF,
            InputFormat.IMAGE,
            InputFormat.DOCX,
            InputFormat.XLSX,
            InputFormat.PPTX,
            InputFormat.HTML,
        ],
        format_options={
            InputFormat.PDF: PdfFormatOption(pipeline_options=options),
            InputFormat.IMAGE: ImageFormatOption(pipeline_options=options),
        },
    )


def extract(path: Path, kind: str) -> tuple[str, DoclingDocument | None]:
    fmt = get_format(kind)
    if fmt is None:
        raise InvalidDocument("Unsupported document format.")
    structured = None
    if fmt.parser == "docling":
        try:
            result = docling_converter().convert(path)
            status = getattr(result, "status", None)
            if status is not None and getattr(status, "name", "") != "SUCCESS":
                raise InvalidDocument(
                    "The document could not be completely extracted."
                )
            structured = result.document
            text = structured.export_to_text()
        except InvalidDocument:
            raise
        except Exception as exc:
            logger.warning("Docling extraction failed for %s", kind, exc_info=True)
            raise InvalidDocument(
                f"The {kind.upper()} document could not be extracted."
            ) from exc
    else:
        text = extract_structured_text(path, kind)
    text = text.strip()
    if not text:
        raise InvalidDocument("No readable text was found.")
    return text, structured


def recover(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        session.execute(
            update(Document)
            .where(Document.status == "processing")
            .values(status="queued", processing_stage=None,
                    indexed_chunks=None, total_chunks=None)
        )


def clean_storage_on_startup(engine: Engine, root: Path) -> None:
    try:
        with Session(engine) as session:
            active = {str(doc_id) for doc_id in session.scalars(select(Document.id))}
        remove_abandoned_files(root, active)
    except Exception:
        logger.warning("Startup document storage cleanup unavailable", exc_info=True)


def process_one(
    engine: Engine,
    settings: Settings,
    index: DocumentIndex,
    delayed_cleanup: dict[UUID, float],
) -> bool:
    root = settings.storage_dir
    now = monotonic()
    for document_id, retry_at in list(delayed_cleanup.items()):
        if retry_at <= now:
            del delayed_cleanup[document_id]
    with Session(engine, expire_on_commit=False) as session:
        with session.begin():
            document = session.scalar(
                select(Document)
                .where(
                    or_(
                        Document.status.in_(("queued", "deleting")),
                        (Document.status == "failed") & Document.index_cleanup_pending,
                    ),
                    Document.id.not_in(delayed_cleanup),
                )
                .order_by(Document.status != "queued", Document.created_at, Document.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if document is None:
                return False
            deleting = document.status == "deleting"
            cleanup_only = document.status == "failed"
            if not deleting and not cleanup_only:
                document.status = "processing"
                document.processing_stage = "extracting"
                document.indexed_chunks = None
                document.total_chunks = None
        if cleanup_only:
            try:
                index.remove(str(document.id))
            except (OpenSearchException, IndexingError):
                delayed_cleanup[document.id] = monotonic() + 2
                logger.warning(
                    "Failed document index cleanup will retry for %s", document.id
                )
            else:
                with session.begin():
                    session.execute(
                        update(Document)
                        .where(Document.id == document.id, Document.status == "failed")
                        .values(index_cleanup_pending=False)
                    )
            return True
        source = original(root, document.id, document.format)
        preview = preview_text(root, document.id)
        temporary = preview.with_suffix(".part")
        if deleting:
            try:
                index.remove(str(document.id))
                source.unlink(missing_ok=True)
                preview.unlink(missing_ok=True)
                temporary.unlink(missing_ok=True)
            except (OSError, OpenSearchException, IndexingError):
                delayed_cleanup[document.id] = monotonic() + 2
                logger.warning("Document cleanup will retry for %s", document.id)
                return True
            with session.begin():
                session.delete(document)
            return True

        active = update(Document).where(
            Document.id == document.id, Document.status == "processing"
        )

        def report_stage(stage: ProcessingStage) -> None:
            with session.begin():
                updated = session.scalar(
                    active.values(processing_stage=stage).returning(Document.id)
                )
            if updated is None:
                raise DocumentDeleted

        def report_progress(completed: int, total: int | None = None) -> None:
            values = {"indexed_chunks": completed}
            if total is not None:
                values["total_chunks"] = total
            with session.begin():
                updated = session.scalar(active.values(**values).returning(Document.id))
            if updated is None:
                raise DocumentDeleted

        status, error = "ready", None
        try:
            if not is_regular_file(source):
                raise InvalidDocument("The managed original is missing or unavailable.")
            text, structured = extract(source, document.format)
            if document.format != "pdf":
                temporary.unlink(missing_ok=True)
                with temporary.open("x", encoding="utf-8") as stream:
                    stream.write(preview_text_content(text))
                temporary.replace(preview)
        except InvalidDocument as exc:
            status, error = "failed", str(exc)
        except Exception:
            logger.warning(
                "Document extraction failed for %s", document.id, exc_info=True
            )
            status, error = (
                "failed",
                "Could not extract text. Check the file and retry.",
            )
        if status != "failed":
            try:
                report_stage("chunking")
                total = 0
                for _chunk in chunks_for(
                    text, structured, size=settings.document_chunk_size,
                    overlap=settings.document_chunk_overlap,
                ):
                    total += 1
                    if total % 256 == 0:
                        report_stage("chunking")
                if total == 0:
                    raise IndexingError("No searchable chunks were produced.")
                report_progress(0, total)
                completed_chunks = 0

                def report_completed(completed: int) -> None:
                    nonlocal completed_chunks
                    if completed > total:
                        raise IndexingError("Chunk count changed during indexing.")
                    completed_chunks = completed
                    report_progress(completed)

                index.replace(
                    document,
                    chunks_for(
                        text,
                        structured,
                        size=settings.document_chunk_size,
                        overlap=settings.document_chunk_overlap,
                    ),
                    report_stage,
                    report_completed,
                )
                if completed_chunks != total:
                    raise IndexingError("Chunk count changed during indexing.")
            except DocumentDeleted:
                return True
            except SQLAlchemyError:
                raise
            except Exception:
                logger.warning("Indexing failed for %s", document.id, exc_info=True)
                status, error = (
                    "failed",
                    "Could not index the document. "
                    "Check OpenSearch and model access, then retry.",
                )
        cleanup_pending = False
        if status == "failed":
            try:
                index.remove(str(document.id))
            except (OpenSearchException, IndexingError):
                cleanup_pending = True
                delayed_cleanup[document.id] = monotonic() + 2
                logger.warning(
                    "Failed document index cleanup will retry for %s", document.id
                )
        with session.begin():
            if status == "ready":
                active = active.values(processing_stage=None)
            updated = session.execute(
                active.values(
                    status=status, error=error, index_cleanup_pending=cleanup_pending,
                    indexed_chunks=None, total_chunks=None,
                )
            )
        if updated.rowcount:
            record_event(
                engine,
                category="document",
                action="processing",
                description="Document processing completed"
                if status == "ready"
                else "Document processing failed",
                status="success" if status == "ready" else "failed",
                document_id=document.id,
                document_name=document.name,
                details={
                    "result": status,
                    "message": "Processing failed; see document status for details."
                    if status == "failed"
                    else None,
                },
            )
        return True


def run_worker(
    engine: Engine, settings: Settings, index: DocumentIndex, stop: Event
) -> None:
    needs_recovery = True
    delayed_cleanup: dict[UUID, float] = {}
    while not stop.is_set():
        try:
            if needs_recovery:
                recover(engine)
                needs_recovery = False
            if not process_one(engine, settings, index, delayed_cleanup):
                stop.wait(0.5)
        except Exception:
            logger.warning("Document worker will retry", exc_info=True)
            needs_recovery = True
            stop.wait(2)
