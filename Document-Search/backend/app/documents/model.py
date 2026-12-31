from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Integer,
    String,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

ProcessingStage = Literal["extracting", "chunking", "embedding", "indexing"]


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'processing', 'ready', 'failed', 'deleting')",
            name="ck_documents_status",
        ),
        CheckConstraint(
            "processing_stage IN ('extracting', 'chunking', 'embedding', 'indexing')",
            name="ck_documents_processing_stage",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(255))
    relative_path: Mapped[str | None] = mapped_column(String(2048))
    format: Mapped[str] = mapped_column(String(8))
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    size: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(16), index=True)
    processing_stage: Mapped[ProcessingStage | None] = mapped_column(String(16))
    indexed_chunks: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_chunks: Mapped[int | None] = mapped_column(Integer, nullable=True)
    index_cleanup_pending: Mapped[bool] = mapped_column(server_default=false())
    error: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
