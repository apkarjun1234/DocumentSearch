from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class ChatConversation(Base):
    __tablename__ = "chat_conversations"
    __table_args__ = (Index("ix_chat_conversations_activity", "last_message_at", "id"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="New chat")
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    last_message_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at",
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint("role IN ('user','assistant')", name="ck_chat_message_role"),
        CheckConstraint(
            "status IN ('pending','generating','completed','cancelled','failed')",
            name="ck_chat_message_status",
        ),
        Index(
            "ix_chat_messages_conversation_created",
            "conversation_id",
            "created_at",
            "id",
        ),
        UniqueConstraint(
            "conversation_id", "request_id", name="uq_chat_message_request"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("chat_conversations.id", ondelete="CASCADE"), nullable=False
    )
    request_id: Mapped[UUID | None] = mapped_column(nullable=True)
    parent_message_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("chat_messages.id", ondelete="SET NULL"), nullable=True
    )
    role: Mapped[str] = mapped_column(String(12), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="completed")
    model: Mapped[str | None] = mapped_column(String(120))
    execution_time_ms: Mapped[int | None] = mapped_column(Integer)
    error_message: Mapped[str | None] = mapped_column(String(500))
    total_contribution: Mapped[float | None] = mapped_column(Float, nullable=True)
    attribution_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    conversation: Mapped[ChatConversation] = relationship(back_populates="messages")
    sources: Mapped[list["ChatMessageSource"]] = relationship(
        back_populates="message",
        cascade="all, delete-orphan",
        order_by="ChatMessageSource.source_order",
    )
    scope_documents: Mapped[list["ChatMessageDocument"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )


class ChatMessageSource(Base):
    __tablename__ = "chat_message_sources"
    __table_args__ = (
        Index("ix_chat_sources_message_order", "message_id", "source_order"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    message_id: Mapped[UUID] = mapped_column(
        ForeignKey("chat_messages.id", ondelete="CASCADE"), nullable=False
    )
    document_id: Mapped[UUID | None] = mapped_column(nullable=True)
    chunk_id: Mapped[str] = mapped_column(String(200), nullable=False)
    source_identifier: Mapped[str] = mapped_column(String(8), nullable=False)
    document_name: Mapped[str] = mapped_column(String(255), nullable=False)
    document_format: Mapped[str | None] = mapped_column(String(8))
    page_number: Mapped[int | None] = mapped_column(Integer)
    contribution_percentage: Mapped[float | None] = mapped_column(Float, nullable=True)
    section_name: Mapped[str | None] = mapped_column(String(500))
    source_excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    relevance_score: Mapped[float] = mapped_column(Float, nullable=False)
    source_order: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    message: Mapped[ChatMessage] = relationship(back_populates="sources")


class ChatConversationDocument(Base):
    __tablename__ = "chat_conversation_documents"

    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("chat_conversations.id", ondelete="CASCADE"), primary_key=True
    )
    # Keep a snapshot when the underlying document is deleted: removing the last
    # association must never silently switch a conversation to global retrieval.
    document_id: Mapped[UUID] = mapped_column(primary_key=True)
    document_name: Mapped[str] = mapped_column(String(255), nullable=False)


class ChatMessageDocument(Base):
    __tablename__ = "chat_message_documents"

    message_id: Mapped[UUID] = mapped_column(
        ForeignKey("chat_messages.id", ondelete="CASCADE"), primary_key=True
    )
    document_id: Mapped[UUID] = mapped_column(primary_key=True)
    document_name: Mapped[str] = mapped_column(String(255), nullable=False)
