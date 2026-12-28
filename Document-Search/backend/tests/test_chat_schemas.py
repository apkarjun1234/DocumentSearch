from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.chat.model import ChatConversation, ChatMessage, ChatMessageSource
from app.chat.routes import (
    ConversationCreate,
    ConversationView,
    MessageView,
    SourceView,
    create_conversation,
    filter_citation_fragment,
    router,
)
from app.db import Base


def test_create_conversation_returns_serializable_orm_response():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(
                settings=SimpleNamespace(ai_chat_enabled=True, ollama_model="qwen3:4b"),
                engine=engine,
            )
        )
    )

    response = create_conversation(ConversationCreate(title="  Example  "), request)

    assert response.title == "Example"
    with Session(engine) as session:
        stored = session.get(ChatConversation, response.id)
        assert stored is not None
        assert ConversationView.model_validate(stored).id == response.id
    engine.dispose()


def test_chat_response_schemas_serialize_orm_relationships():
    now = datetime.now(timezone.utc)
    message = ChatMessage(
        id=uuid4(),
        role="assistant",
        content="Policy details [S1].",
        status="completed",
        created_at=now,
    )
    message.sources = [
        ChatMessageSource(
            id=uuid4(),
            source_identifier="S1",
            document_id=uuid4(),
            document_name="policy.pdf",
            page_number=2,
            source_excerpt="Annual leave allowance.",
            relevance_score=0.9,
        )
    ]

    response = MessageView.model_validate(message)
    source = SourceView.model_validate(message.sources[0])

    assert response.sources[0].source_identifier == "S1"
    assert response.created_at == now
    assert source.page_number == 2
    assert source.document_id == message.sources[0].document_id


def test_citation_filter_handles_split_valid_and_fabricated_references():
    valid = {"[S1]"}
    emitted = []
    pending = ""
    for token in ("Answer ", "[S", "1] and ", "[S9]", "."):
        safe, pending = filter_citation_fragment(pending + token, valid)
        emitted.append(safe)
    safe, pending = filter_citation_fragment(pending, valid, final=True)
    emitted.extend((safe, pending))

    assert "".join(emitted) == "Answer [S1] and ."


def test_failed_retrieval_does_not_leave_a_duplicateable_user_message(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    app = FastAPI()
    app.include_router(router)
    app.state.engine = engine
    app.state.settings = SimpleNamespace(
        ai_chat_enabled=True,
        ollama_model="qwen3:4b",
        chat_history_max_messages=10,
        rag_top_k=6,
        rag_max_context_chars=16000,
    )
    app.state.chat_locks = {}
    app.state.chat_semaphore = __import__("asyncio").Semaphore(1)

    class AvailableProvider:
        async def status(self):
            return {"available": True, "model_available": True}

    app.state.ollama = AvailableProvider()

    def fail_search(*_args, **_kwargs):
        raise RuntimeError("search unavailable")

    monkeypatch.setattr("app.chat.routes.execute_search", fail_search)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        create_response = client.post("/api/v1/chat/conversations", json={})
        assert create_response.status_code == 200, create_response.text
        conversation = create_response.json()
        response = client.post(
            f"/api/v1/chat/conversations/{conversation['id']}/messages",
            json={"content": "Question"},
        )
        history = client.get(
            f"/api/v1/chat/conversations/{conversation['id']}/messages"
        ).json()

    assert response.status_code == 503
    assert history["items"] == []
    engine.dispose()
