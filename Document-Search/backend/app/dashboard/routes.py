from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import Date, cast, func, select
from sqlalchemy.orm import Session

from app.documents.http import DocumentRoute
from app.documents.model import Document
from app.documents.routes import DocumentView

router = APIRouter(
    prefix="/api/v1/dashboard", tags=["dashboard"], route_class=DocumentRoute
)


class UploadActivityPoint(BaseModel):
    date: date
    count: int


class FormatMetric(BaseModel):
    format: str
    count: int
    size_bytes: int


class DashboardSummary(BaseModel):
    total_documents: int
    storage_bytes: int
    uploaded_today: int
    uploaded_this_month: int
    uploaded_last_7_days: int
    folder_count: int
    processing_count: int
    failed_count: int
    activity_days: int
    upload_activity: list[UploadActivityPoint]
    formats: list[FormatMetric]
    recent_documents: list[DocumentView]
    largest_documents: list[DocumentView]


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine, expire_on_commit=False) as session:
        yield session


def utc_day(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.astimezone(UTC).date() if value.tzinfo else value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


@router.get("/summary", response_model=DashboardSummary)
def dashboard_summary(
    request: Request,
    days: int = Query(default=7, ge=7, le=30),
) -> DashboardSummary:
    if days not in (7, 30):
        raise HTTPException(status_code=422, detail="days must be 7 or 30")
    now = datetime.now(UTC)
    today = now.date()
    today_start = datetime.combine(today, time.min, tzinfo=UTC)
    tomorrow_start = today_start + timedelta(days=1)
    month_start = today.replace(day=1)
    month_start_dt = datetime.combine(month_start, time.min, tzinfo=UTC)
    first_activity_day = today - timedelta(days=days - 1)
    activity_start = datetime.combine(first_activity_day, time.min, tzinfo=UTC)

    with Session(request.app.state.engine, expire_on_commit=False) as session:
        eligible = Document.status != "deleting"
        total_documents = (
            session.scalar(select(func.count()).select_from(Document).where(eligible))
            or 0
        )
        storage_bytes = (
            session.scalar(
                select(func.coalesce(func.sum(Document.size), 0))
                .select_from(Document)
                .where(eligible)
            )
            or 0
        )

        def count_created_since(start: datetime, end: datetime | None = None) -> int:
            conditions = [eligible, Document.created_at >= start]
            if end is not None:
                conditions.append(Document.created_at < end)
            return (
                session.scalar(
                    select(func.count()).select_from(Document).where(*conditions)
                )
                or 0
            )

        uploaded_today = count_created_since(today_start, tomorrow_start)
        uploaded_this_month = count_created_since(month_start_dt, tomorrow_start)
        uploaded_last_7_days = count_created_since(
            datetime.combine(today - timedelta(days=6), time.min, tzinfo=UTC),
            tomorrow_start,
        )
        processing_count = (
            session.scalar(
                select(func.count())
                .select_from(Document)
                .where(eligible, Document.status.in_(("queued", "processing")))
            )
            or 0
        )
        failed_count = (
            session.scalar(
                select(func.count())
                .select_from(Document)
                .where(eligible, Document.status == "failed")
            )
            or 0
        )

        format_rows = session.execute(
            select(
                Document.format,
                func.count(),
                func.coalesce(func.sum(Document.size), 0),
            )
            .where(eligible)
            .group_by(Document.format)
            .order_by(func.count().desc(), Document.format.asc())
        ).all()
        formats = [
            FormatMetric(format=file_format, count=count, size_bytes=size_bytes)
            for file_format, count, size_bytes in format_rows
        ]

        if session.bind and session.bind.dialect.name == "postgresql":
            activity_day = cast(func.timezone("UTC", Document.created_at), Date)
        else:
            activity_day = func.date(Document.created_at)
        activity_rows = session.execute(
            select(activity_day, func.count())
            .where(
                eligible,
                Document.created_at >= activity_start,
                Document.created_at < tomorrow_start,
            )
            .group_by(activity_day)
        ).all()
        counts_by_day = {
            parsed: count
            for raw_day, count in activity_rows
            if (parsed := utc_day(raw_day)) is not None
        }
        upload_activity = [
            UploadActivityPoint(
                date=first_activity_day + timedelta(days=offset),
                count=counts_by_day.get(first_activity_day + timedelta(days=offset), 0),
            )
            for offset in range(days)
        ]

        # Folder paths are already stored as metadata. Read only distinct paths, not
        # document payloads, and count each unique ancestor directory once.
        paths = session.scalars(
            select(Document.relative_path)
            .where(eligible, Document.relative_path.is_not(None))
            .distinct()
        )
        folders: set[str] = set()
        for path in paths:
            parts = [part for part in path.replace("\\", "/").split("/") if part]
            for index in range(1, len(parts)):
                folders.add("/".join(parts[:index]))

        recent_documents = session.scalars(
            select(Document)
            .where(eligible)
            .order_by(Document.created_at.desc(), Document.id)
            .limit(8)
        ).all()
        largest_documents = session.scalars(
            select(Document)
            .where(eligible)
            .order_by(Document.size.desc(), Document.created_at.desc(), Document.id)
            .limit(5)
        ).all()

        return DashboardSummary(
            total_documents=total_documents,
            storage_bytes=storage_bytes,
            uploaded_today=uploaded_today,
            uploaded_this_month=uploaded_this_month,
            uploaded_last_7_days=uploaded_last_7_days,
            folder_count=len(folders),
            processing_count=processing_count,
            failed_count=failed_count,
            activity_days=days,
            upload_activity=upload_activity,
            formats=formats,
            recent_documents=[
                DocumentView.model_validate(row) for row in recent_documents
            ],
            largest_documents=[
                DocumentView.model_validate(row) for row in largest_documents
            ],
        )
