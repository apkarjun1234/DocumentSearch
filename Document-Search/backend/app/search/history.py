import logging
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    Index,
    Integer,
    String,
    func,
    select,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.db import Base
from app.documents.http import DocumentRoute, error

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["search history"], route_class=DocumentRoute)


class SearchHistory(Base):
    __tablename__ = "search_history"
    __table_args__ = (
        CheckConstraint(
            "mode IN ('keyword', 'semantic', 'hybrid')", name="ck_history_mode"
        ),
        CheckConstraint(
            "result_count >= 0 AND took_ms >= 0", name="ck_history_metrics"
        ),
        Index("ix_search_history_created_id", "created_at", "id"),
        Index("ix_search_history_mode_created", "mode", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    query: Mapped[str] = mapped_column(String(1000), nullable=False)
    mode: Mapped[str] = mapped_column(String(8), nullable=False)
    result_count: Mapped[int] = mapped_column(Integer, nullable=False)
    took_ms: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class HistoryView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    query: str
    mode: Literal["keyword", "semantic", "hybrid"]
    result_count: int
    took_ms: float
    created_at: datetime


class HistoryPage(BaseModel):
    items: list[HistoryView]
    total: int
    page: int
    page_size: int


def record_history(
    engine, execution_id: UUID, query: str, mode: str, total: int, took_ms: float
) -> None:
    try:
        with Session(engine) as session, session.begin():
            session.add(
                SearchHistory(
                    id=execution_id,
                    query=query,
                    mode=mode,
                    result_count=total,
                    took_ms=took_ms,
                )
            )
    except IntegrityError:
        # A repeated execution ID is an idempotent retry.
        logger.debug("Search history execution already recorded")
    except Exception:
        logger.warning("Unable to record search history")


@router.get("/search-history", response_model=HistoryPage)
def list_history(
    request: Request,
    page: Annotated[int, Query(ge=1, le=100000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    query: Annotated[str | None, Query(max_length=1000)] = None,
    mode: Literal["keyword", "semantic", "hybrid"] | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    sort: Literal["newest", "oldest"] = "newest",
) -> HistoryPage:
    if start_date and end_date and start_date > end_date:
        raise error(422, "invalid_date_range", "Start date must not be after end date.")
    conditions = []
    if query and query.strip():
        escaped = (
            query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        )
        conditions.append(SearchHistory.query.ilike(f"%{escaped}%", escape="\\"))
    if mode:
        conditions.append(SearchHistory.mode == mode)
    if start_date:
        conditions.append(
            SearchHistory.created_at >= datetime.combine(start_date, time.min, UTC)
        )
    if end_date and end_date < date.max:
        conditions.append(
            SearchHistory.created_at
            < datetime.combine(end_date + timedelta(days=1), time.min, UTC)
        )
    order = (
        (SearchHistory.created_at.desc(), SearchHistory.id.desc())
        if sort == "newest"
        else (SearchHistory.created_at.asc(), SearchHistory.id.asc())
    )
    with Session(request.app.state.engine) as session:
        total = (
            session.scalar(
                select(func.count()).select_from(SearchHistory).where(*conditions)
            )
            or 0
        )
        items = session.scalars(
            select(SearchHistory)
            .where(*conditions)
            .order_by(*order)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return HistoryPage(
            items=[HistoryView.model_validate(item) for item in items],
            total=total,
            page=page,
            page_size=page_size,
        )


@router.delete("/search-history", status_code=204)
def clear_history(request: Request) -> None:
    from sqlalchemy import delete

    with Session(request.app.state.engine) as session, session.begin():
        session.execute(delete(SearchHistory))


@router.delete("/search-history/{history_id}", status_code=204)
def delete_history(history_id: UUID, request: Request) -> None:
    with Session(request.app.state.engine) as session, session.begin():
        history = session.get(SearchHistory, history_id)
        if history is None:
            raise error(404, "history_not_found", "Search history entry not found.")
        session.delete(history)
