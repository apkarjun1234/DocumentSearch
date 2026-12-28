import hashlib
import json
import logging
import unicodedata
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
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


def normalize_query(query: str) -> str:
    normalized = unicodedata.normalize("NFKC", query).casefold()
    return " ".join(normalized.split())


def normalized_formats(formats: list[str] | None) -> list[str]:
    return sorted({value.strip().lower() for value in formats or [] if value.strip()})


def search_identity(
    query: str,
    mode: str,
    formats: list[str] | None,
    from_date: date | None,
    to_date: date | None,
) -> str:
    identity = [
        normalize_query(query),
        mode,
        normalized_formats(formats),
        from_date.isoformat() if from_date else None,
        to_date.isoformat() if to_date else None,
    ]
    serialized = json.dumps(identity, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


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
        Index("ix_search_history_identity_created", "identity_key", "created_at"),
        Index("uq_search_history_dedupe_key", "dedupe_key", unique=True),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    query: Mapped[str] = mapped_column(String(1000), nullable=False)
    mode: Mapped[str] = mapped_column(String(8), nullable=False)
    result_count: Mapped[int] = mapped_column(Integer, nullable=False)
    took_ms: Mapped[float] = mapped_column(Float, nullable=False)
    formats: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    filter_metadata_known: Mapped[bool] = mapped_column(Boolean, nullable=False)
    from_date: Mapped[date | None] = mapped_column(Date)
    to_date: Mapped[date | None] = mapped_column(Date)
    identity_key: Mapped[str] = mapped_column(String(64), nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(64), nullable=False)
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
    formats: list[str]
    filter_metadata_known: bool
    from_date: date | None
    to_date: date | None
    created_at: datetime
    occurrence_count: int = 1


class HistoryPage(BaseModel):
    items: list[HistoryView]
    total: int
    page: int
    page_size: int


def record_history(
    engine,
    execution_id: UUID,
    query: str,
    mode: str,
    total: int,
    took_ms: float,
    formats: list[str] | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> None:
    canonical_formats = normalized_formats(formats)
    identity_key = search_identity(query, mode, canonical_formats, from_date, to_date)
    values = {
        "id": execution_id,
        "query": query,
        "mode": mode,
        "result_count": total,
        "took_ms": took_ms,
        "formats": canonical_formats,
        "filter_metadata_known": True,
        "from_date": from_date,
        "to_date": to_date,
        "identity_key": identity_key,
        "dedupe_key": identity_key,
    }
    updates = {
        "query": query,
        "mode": mode,
        "result_count": total,
        "took_ms": took_ms,
        "formats": canonical_formats,
        "filter_metadata_known": True,
        "from_date": from_date,
        "to_date": to_date,
        "identity_key": identity_key,
        "created_at": func.now(),
    }
    try:
        dialect = engine.dialect.name
        if dialect == "postgresql":
            from sqlalchemy.dialects.postgresql import insert

            statement = insert(SearchHistory).values(**values)
        elif dialect == "sqlite":
            from sqlalchemy.dialects.sqlite import insert

            statement = insert(SearchHistory).values(**values)
        else:
            with Session(engine) as session, session.begin():
                existing = session.scalar(
                    select(SearchHistory)
                    .where(SearchHistory.dedupe_key == identity_key)
                    .with_for_update()
                )
                if existing is None:
                    session.add(SearchHistory(**values))
                else:
                    for key, value in updates.items():
                        setattr(existing, key, value)
            return
        statement = statement.on_conflict_do_update(
            index_elements=[SearchHistory.dedupe_key], set_=updates
        )
        with Session(engine) as session, session.begin():
            session.execute(statement)
    except IntegrityError:
        # A repeated execution ID is an idempotent retry. The database unique
        # identity constraint serializes equivalent requests across workers.
        logger.debug("Search history execution or identity already recorded")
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
    latest = select(
        SearchHistory.id.label("history_id"),
        func.row_number()
        .over(
            partition_by=SearchHistory.identity_key,
            order_by=(SearchHistory.created_at.desc(), SearchHistory.id.desc()),
        )
        .label("identity_rank"),
        func.count()
        .over(partition_by=SearchHistory.identity_key)
        .label("occurrence_count"),
    ).subquery()
    with Session(request.app.state.engine) as session:
        total = (
            session.scalar(
                select(func.count())
                .select_from(SearchHistory)
                .join(latest, latest.c.history_id == SearchHistory.id)
                .where(latest.c.identity_rank == 1, *conditions)
            )
            or 0
        )
        rows = session.execute(
            select(SearchHistory)
            .add_columns(latest.c.occurrence_count)
            .join(latest, latest.c.history_id == SearchHistory.id)
            .where(latest.c.identity_rank == 1, *conditions)
            .order_by(*order)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return HistoryPage(
            items=[
                HistoryView.model_validate(item).model_copy(
                    update={"occurrence_count": occurrence_count}
                )
                for item, occurrence_count in rows
            ],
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
    from sqlalchemy import delete

    with Session(request.app.state.engine) as session, session.begin():
        history = session.get(SearchHistory, history_id)
        if history is None:
            raise error(404, "history_not_found", "Search history entry not found.")
        session.execute(
            delete(SearchHistory).where(
                SearchHistory.identity_key == history.identity_key
            )
        )
