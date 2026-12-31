import csv
import io
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.audit.model import AuditEvent
from app.audit.service import record_event
from app.documents.http import DocumentRoute, error

router = APIRouter(
    prefix="/api/v1/audit-logs", tags=["audit"], route_class=DocumentRoute
)


class AuditView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    category: str
    action: str
    description: str
    status: str
    document_id: UUID | None
    document_name: str | None
    search_query: str | None
    details: dict
    created_at: datetime


class Filters:
    def __init__(
        self,
        from_date: date | None = None,
        to_date: date | None = None,
        category: str | None = None,
        action: str | None = None,
        status: str | None = None,
        query: str | None = Query(None, max_length=200),
        document_name: str | None = Query(None, max_length=200),
        search_query: str | None = Query(None, max_length=200),
    ):
        if from_date and to_date and from_date > to_date:
            raise error(
                422,
                "invalid_date_range",
                "The start date must not be after the end date.",
            )
        self.from_date, self.to_date = from_date, to_date
        self.category, self.action, self.status = category, action, status
        self.query, self.document_name, self.search_query = (
            query,
            document_name,
            search_query,
        )

    def conditions(self, *, dates_only=False):
        conditions = []
        if self.from_date:
            conditions.append(
                AuditEvent.created_at >= datetime.combine(self.from_date, time.min, UTC)
            )
        if self.to_date:
            conditions.append(
                AuditEvent.created_at
                < datetime.combine(self.to_date + timedelta(days=1), time.min, UTC)
            )
        if dates_only:
            return conditions
        for field in ("category", "action", "status"):
            value = getattr(self, field)
            if value:
                conditions.append(getattr(AuditEvent, field) == value)

        def contains(column, value):
            escaped = (
                value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            )
            return column.ilike(f"%{escaped}%", escape="\\")

        if self.query:
            conditions.append(
                or_(
                    *(
                        contains(col, self.query)
                        for col in (
                            AuditEvent.description,
                            AuditEvent.document_name,
                            AuditEvent.search_query,
                        )
                    )
                )
            )
        if self.document_name:
            conditions.append(contains(AuditEvent.document_name, self.document_name))
        if self.search_query:
            conditions.append(contains(AuditEvent.search_query, self.search_query))
        return conditions


FilterDep = Annotated[Filters, Depends()]


class ImportSummary(BaseModel):
    accepted: int = Field(ge=0, le=100000)
    skipped: int = Field(ge=0, le=100000)
    failed: int = Field(ge=0, le=100000)


@router.post("/import-summary", status_code=202)
def import_summary(payload: ImportSummary, request: Request):
    record_event(
        request.app.state.engine,
        category="document",
        action="import_summary",
        description="Directory import completed (browser report)",
        status="failed" if payload.failed else "success",
        details=payload.model_dump(),
    )
    return {"accepted": True}


@router.get("/summary")
def summary(request: Request, filters: FilterDep):
    with Session(request.app.state.engine) as session:
        rows = session.execute(
            select(AuditEvent.action, AuditEvent.status, func.count())
            .where(*filters.conditions(dates_only=True))
            .group_by(AuditEvent.action, AuditEvent.status)
        ).all()
    result = {
        "total": 0,
        "uploads": 0,
        "searches": 0,
        "downloads": 0,
        "previews": 0,
        "failed": 0,
    }
    for action, status, count in rows:
        result["total"] += count
        if status == "failed":
            result["failed"] += count
        elif status == "success" and action in {
            "upload",
            "import",
            "search",
            "download",
            "preview",
        }:
            key = {
                "upload": "uploads",
                "import": "uploads",
                "search": "searches",
                "download": "downloads",
                "preview": "previews",
            }[action]
            result[key] += count
    return result


def safe_csv(value):
    text = "" if value is None else str(value)
    return (
        "'" + text
        if text.lstrip(" \t\r\n").startswith(("=", "+", "-", "@"))
        or text.startswith(("\t", "\r", "\n"))
        else text
    )


@router.get("/export.csv")
def export(request: Request, filters: FilterDep):
    engine = request.app.state.engine
    conditions = filters.conditions()

    def rows():
        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer)
        writer.writerow(
            [
                "Date and time (UTC)",
                "Category",
                "Activity",
                "Status",
                "Description",
                "Document",
                "Search query",
            ]
        )
        yield buffer.getvalue()
        with Session(engine) as session:
            statement = (
                select(AuditEvent)
                .where(*conditions)
                .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
                .execution_options(yield_per=500)
            )
            for event in session.scalars(statement):
                buffer.seek(0)
                buffer.truncate(0)
                timestamp = event.created_at
                if timestamp.tzinfo is None:
                    timestamp = timestamp.replace(tzinfo=UTC)
                values = [
                    timestamp.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S UTC"),
                    event.category.replace("_", " ").title(),
                    event.action.replace("_", " ").title(),
                    "Cancelled"
                    if event.action == "response_cancelled"
                    else event.status.title(),
                    event.description,
                    event.document_name,
                    event.search_query,
                ]
                writer.writerow([safe_csv(value) for value in values])
                yield buffer.getvalue()

    return StreamingResponse(
        rows(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=audit-activity.csv"},
    )


@router.get("")
def list_events(
    request: Request,
    filters: FilterDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
):
    conditions = filters.conditions()
    with Session(request.app.state.engine) as session:
        total = (
            session.scalar(
                select(func.count()).select_from(AuditEvent).where(*conditions)
            )
            or 0
        )
        events = session.scalars(
            select(AuditEvent)
            .where(*conditions)
            .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return {
            "items": [AuditView.model_validate(item) for item in events],
            "total": total,
            "page": page,
            "page_size": page_size,
        }


@router.get("/{event_id}", response_model=AuditView)
def get_event(event_id: UUID, request: Request):
    with Session(request.app.state.engine) as session:
        event = session.get(AuditEvent, event_id)
        if event is None:
            raise error(404, "audit_not_found", "Activity not found.")
        return AuditView.model_validate(event)
