import contextlib
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID, uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.chat.model import ChatConversation, ChatMessage, ChatMessageSource
from app.chat.routes import (
    ConversationCreate,
    ConversationView,
    GenerationStopped,
    MessageView,
    SourceView,
    await_or_stop,
    create_conversation,
    filter_citation_fragment,
    recover_interrupted_generations,
    router,
    simple_greeting,
    wait_for_embedding_model,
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
    now = datetime.now(UTC)
    message = ChatMessage(
        id=uuid4(),
        role="assistant",
        content="Policy details [S1].",
        status="completed",
        created_at=now,
        updated_at=now,
    )
    message.sources = [
        ChatMessageSource(
            id=uuid4(),
            source_identifier="S1",
            document_id=uuid4(),
            document_name="policy.pdf",
            chunk_id="chunk-2",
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


def test_failed_retrieval_is_persisted_once_and_idempotency_key_is_enforced(
    monkeypatch,
):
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
        chat_history_max_chars=4000,
        rag_top_k=6,
        rag_max_context_chars=16000,
    )
    app.state.chat_locks = {}
    app.state.chat_generations = {}
    app.state.chat_semaphore = __import__("asyncio").Semaphore(1)

    class AvailableProvider:
        async def status(self):
            return {"available": True, "model_available": True}

    app.state.ollama = AvailableProvider()

    def fail_search(*_args, **_kwargs):
        from app.documents.http import error

        raise error(503, "search_unavailable", "Search is temporarily unavailable.")

    monkeypatch.setattr("app.chat.routes.execute_search", fail_search)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        create_response = client.post("/api/v1/chat/conversations", json={})
        assert create_response.status_code == 200, create_response.text
        conversation = create_response.json()
        request_id = str(uuid4())
        response = client.post(
            f"/api/v1/chat/conversations/{conversation['id']}/messages",
            json={"content": "Question", "request_id": request_id},
        )
        duplicate = client.post(
            f"/api/v1/chat/conversations/{conversation['id']}/messages",
            json={"content": "Question", "request_id": request_id},
        )
        history = client.get(
            f"/api/v1/chat/conversations/{conversation['id']}/messages"
        ).json()

    assert response.status_code == 200
    assert "event: failed" in response.text
    assert duplicate.status_code == 409
    assert len(history["items"]) == 2
    assert history["items"][0]["role"] == "user"
    assert history["items"][1]["status"] == "failed"
    expected = (
        "Search is temporarily unavailable. Check the search service and try again."
    )
    assert expected in response.text
    assert history["items"][1]["error_message"] == expected
    engine.dispose()


def test_chat_stream_persists_validated_sources_and_exact_stream_content(monkeypatch):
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
        chat_history_max_chars=4000,
        rag_top_k=6,
        rag_max_context_chars=16000,
    )
    app.state.chat_locks = {}
    app.state.chat_generations = {}
    app.state.chat_semaphore = __import__("asyncio").Semaphore(1)

    class Provider:
        async def status(self):
            return {"available": True, "model_available": True}

        async def stream(self, messages):
            assert "Annual leave allowance" in messages[0]["content"]
            yield "The policy provides annual leave [S1]."

    app.state.ollama = Provider()
    document_id = uuid4()
    chunk_id = "chunk-7"
    retrieval_calls = []

    def search(payload, _request):
        retrieval_calls.append(payload)
        return SimpleNamespace(
            results=[
                SimpleNamespace(
                    document_id=document_id,
                    title="leave_policy.pdf",
                    format="pdf",
                    chunks=[
                        SimpleNamespace(
                            chunk_id=chunk_id,
                            snippet="Annual leave allowance is 18 days.",
                            score=0.03,
                            page_start=4,
                        )
                    ],
                )
            ]
        )

    monkeypatch.setattr("app.chat.routes.execute_search", search)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        conversation = client.post("/api/v1/chat/conversations", json={}).json()
        response = client.post(
            f"/api/v1/chat/conversations/{conversation['id']}/messages",
            json={"content": "How much annual leave is available?"},
        )
        details = client.get(f"/api/v1/chat/conversations/{conversation['id']}").json()

    assistant = details["messages"][-1]
    assert response.status_code == 200
    assert retrieval_calls[0].record_history is False
    assert "event: completed" in response.text
    assert assistant["content"] == "The policy provides annual leave [S1]."
    assert assistant["sources"][0]["document_id"] == str(document_id)
    assert assistant["sources"][0]["chunk_id"] == chunk_id
    assert assistant["sources"][0]["page_number"] == 4
    engine.dispose()


def test_unsupported_and_partially_supported_answers_are_not_streamed(monkeypatch):
    import asyncio

    from app.chat.routes import INSUFFICIENT_EVIDENCE

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    app = FastAPI()
    app.include_router(router)
    app.state.engine = engine
    app.state.settings = SimpleNamespace(
        ai_chat_enabled=True,
        ollama_model="local",
        chat_history_max_messages=10,
        chat_history_max_chars=4000,
        rag_top_k=4,
        rag_max_context_chars=8000,
    )
    app.state.chat_locks = {}
    app.state.chat_generations = {}
    app.state.chat_semaphore = asyncio.Semaphore(1)
    outputs = iter(
        [
            "The glucose range is 70 to 99 [S1].",
            "Employees receive 18 paid leave days [S1]. The glucose range is 70 to 99.",
        ]
    )

    class Provider:
        async def status(self):
            return {"available": True, "model_available": True}

        async def stream(self, _messages):
            yield next(outputs)

    app.state.ollama = Provider()

    def search(_payload, _request):
        return SimpleNamespace(
            results=[
                SimpleNamespace(
                    document_id=uuid4(),
                    title="leave.pdf",
                    format="pdf",
                    chunks=[
                        SimpleNamespace(
                            chunk_id="chunk-1",
                            snippet="Employees receive 18 paid leave days.",
                            score=0.03,
                            page_start=1,
                        )
                    ],
                )
            ]
        )

    monkeypatch.setattr("app.chat.routes.execute_search", search)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        cid = client.post("/api/v1/chat/conversations", json={}).json()["id"]
        responses = [
            client.post(
                f"/api/v1/chat/conversations/{cid}/messages", json={"content": question}
            )
            for question in ("What is glucose?", "What about leave and glucose?")
        ]
        messages = client.get(f"/api/v1/chat/conversations/{cid}/messages").json()[
            "items"
        ]
    assistants = [message for message in messages if message["role"] == "assistant"]
    assert all("event: completed" in response.text for response in responses)
    assert all("70 to 99" not in response.text for response in responses)
    assert assistants[0]["content"] == INSUFFICIENT_EVIDENCE
    assert assistants[0]["attribution_status"] == "unavailable"
    assert assistants[0]["sources"] == []
    assert assistants[1]["content"] == "Employees receive 18 paid leave days [S1]."
    assert assistants[1]["attribution_status"] == "filtered"
    assert len(assistants[1]["sources"]) == 1
    engine.dispose()


def test_relevant_passage_fallback_is_exact_and_persisted(monkeypatch):
    import asyncio

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    app = FastAPI()
    app.include_router(router)
    app.state.engine = engine
    app.state.settings = SimpleNamespace(
        ai_chat_enabled=True,
        ollama_model="local",
        chat_history_max_messages=10,
        chat_history_max_chars=4000,
        rag_top_k=4,
        rag_max_context_chars=8000,
    )
    app.state.chat_locks = {}
    app.state.chat_generations = {}
    app.state.chat_semaphore = asyncio.Semaphore(1)

    class Provider:
        async def status(self):
            return {"available": True, "model_available": True}

        async def stream(self, _messages):
            yield "Textiles use a fictional number of 98765 liters [S1]."

    app.state.ollama = Provider()
    source_text = "GreenThread Textiles report. Water recovery was 96.4 percent."

    def search(_payload, _request):
        return SimpleNamespace(
            results=[
                SimpleNamespace(
                    document_id=uuid4(),
                    title="textiles.html",
                    format="html",
                    chunks=[
                        SimpleNamespace(
                            chunk_id="textiles-1",
                            snippet=source_text,
                            full_text=source_text,
                            score=0.03,
                            page_start=None,
                        )
                    ],
                )
            ]
        )

    monkeypatch.setattr("app.chat.routes.execute_search", search)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        cid = client.post("/api/v1/chat/conversations", json={}).json()["id"]
        response = client.post(
            f"/api/v1/chat/conversations/{cid}/messages", json={"content": "Textiles"}
        )
        answer = client.get(f"/api/v1/chat/conversations/{cid}/messages").json()[
            "items"
        ][-1]
    assert "98765" not in response.text
    assert "Relevant sentences from your documents" in answer["content"]
    assert "Water recovery was 96.4 percent." in answer["content"]
    assert answer["attribution_status"] == "extractive"
    assert answer["sources"][0]["source_excerpt"] == source_text
    assert answer["document_sources"][0]["contribution_percentage"] == 100.0
    engine.dispose()


def test_conversation_crud_and_invalid_identifier_responses():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    app = FastAPI()
    app.include_router(router)
    app.state.engine = engine
    app.state.settings = SimpleNamespace(ai_chat_enabled=True, ollama_model="qwen3:4b")
    app.state.chat_locks = {}
    app.state.chat_generations = {}
    with TestClient(app, base_url="http://127.0.0.1") as client:
        created = client.post(
            "/api/v1/chat/conversations", json={"title": "  First chat  "}
        )
        assert created.status_code == 200, created.text
        conversation_id = created.json()["id"]
        listing = client.get("/api/v1/chat/conversations?page=1&page_size=10")
        renamed = client.patch(
            f"/api/v1/chat/conversations/{conversation_id}",
            json={"title": "Renamed chat"},
        )
        details = client.get(f"/api/v1/chat/conversations/{conversation_id}")
        missing = client.get(f"/api/v1/chat/conversations/{uuid4()}")
        deleted = client.delete(f"/api/v1/chat/conversations/{conversation_id}")

    assert created.status_code == 200
    assert created.json()["title"] == "First chat"
    assert listing.json()["total"] == 1
    assert renamed.json()["title"] == "Renamed chat"
    assert details.status_code == 200
    assert details.json()["messages"] == []
    assert missing.status_code == 404
    assert deleted.status_code == 204
    engine.dispose()


def test_greetings_are_answered_without_retrieval():
    assert simple_greeting("Hello!") == (
        "Hello! Ask me a question about the documents in your DocuVault library."
    )
    assert simple_greeting("Thank you") is not None
    assert simple_greeting("How many leave days are available?") is None


def test_history_omits_unverified_assistant_answers():
    from app.chat.routes import safe_history_rows

    rows = [
        SimpleNamespace(role="user", content="Question", attribution_status=None),
        SimpleNamespace(
            role="assistant", content="Unsupported", attribution_status="unavailable"
        ),
        SimpleNamespace(
            role="assistant", content="Partial", attribution_status="partial"
        ),
        SimpleNamespace(role="assistant", content="Legacy", attribution_status=None),
        SimpleNamespace(
            role="assistant", content="Supported", attribution_status="available"
        ),
        SimpleNamespace(
            role="assistant",
            content="Library listing",
            attribution_status="not_applicable",
        ),
    ]
    assert [row["content"] for row in safe_history_rows(rows)] == [
        "Question",
        "Supported",
        "Library listing",
    ]


def test_retry_and_regenerate_reuse_user_turn_without_duplicate_messages(monkeypatch):
    import asyncio
    from datetime import UTC, datetime

    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 1, 1, tzinfo=UTC)

    # Reproduce systems where successive message timestamps have equal precision.
    monkeypatch.setattr("app.chat.routes.datetime", FixedDatetime)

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
        chat_history_max_chars=4000,
        rag_top_k=6,
        rag_max_context_chars=16000,
    )
    app.state.chat_locks = {}
    app.state.chat_generations = {}
    app.state.chat_semaphore = asyncio.Semaphore(1)

    class Provider:
        async def status(self):
            return {"available": True, "model_available": True}

    app.state.ollama = Provider()
    attempts = 0

    def search(payload, _request):
        nonlocal attempts
        assert payload.record_history is False
        attempts += 1
        if attempts == 1:
            raise RuntimeError("temporary retrieval failure")
        return SimpleNamespace(results=[])

    monkeypatch.setattr("app.chat.routes.execute_search", search)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        conversation = client.post("/api/v1/chat/conversations", json={}).json()
        path = f"/api/v1/chat/conversations/{conversation['id']}/messages"
        failed = client.post(path, json={"content": "Question"})
        first_rows = client.get(path).json()["items"]
        failed_id = first_rows[-1]["id"]
        retried = client.post(f"/api/v1/chat/messages/{failed_id}/retry")
        retry_rows = client.get(path).json()["items"]
        regenerated_id = retry_rows[-1]["id"]
        regenerated = client.post(f"/api/v1/chat/messages/{regenerated_id}/regenerate")
        final_rows = client.get(path).json()["items"]

    assert "event: failed" in failed.text
    assert retried.status_code == 200 and "event: completed" in retried.text
    assert regenerated.status_code == 200 and "event: completed" in regenerated.text
    assert sum(row["role"] == "user" for row in final_rows) == 1
    assert sum(row["role"] == "assistant" for row in final_rows) == 3
    assert final_rows[-2]["parent_message_id"] == failed_id
    assert final_rows[-1]["parent_message_id"] == regenerated_id
    assert attempts == 3
    engine.dispose()


def test_chat_falls_back_to_keyword_while_embedding_model_is_loading(monkeypatch):
    import asyncio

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
        chat_history_max_chars=4000,
        rag_top_k=6,
        rag_max_context_chars=16000,
    )
    app.state.chat_locks = {}
    app.state.chat_generations = {}
    app.state.chat_semaphore = asyncio.Semaphore(1)
    app.state.embedding_status = "loading"

    class Provider:
        async def status(self):
            return {"available": True, "model_available": True}

        async def stream(self, messages):
            assert "18 paid leave days" in messages[0]["content"]
            yield "Employees receive 18 days [S1]."

    app.state.ollama = Provider()
    modes = []

    def search(payload, _request):
        modes.append(payload.mode)
        return SimpleNamespace(
            results=[
                SimpleNamespace(
                    document_id=uuid4(),
                    title="leave_policy.pdf",
                    format="pdf",
                    chunks=[
                        SimpleNamespace(
                            chunk_id="chunk-1",
                            snippet="Employees receive 18 paid leave days annually.",
                            score=1.2,
                            page_start=2,
                        )
                    ],
                )
            ]
        )

    async def still_loading(*_args, **_kwargs):
        return False

    monkeypatch.setattr("app.chat.routes.execute_search", search)
    monkeypatch.setattr("app.chat.routes.wait_for_embedding_model", still_loading)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        status = client.get("/api/v1/chat/status").json()
        conversation = client.post("/api/v1/chat/conversations", json={}).json()
        response = client.post(
            f"/api/v1/chat/conversations/{conversation['id']}/messages",
            json={"content": "Summarize the employee leave policy."},
        )

    assert status["embedding_status"] == "loading"
    assert "event: retrieval" in response.text
    assert '"retrieval_mode": "keyword"' in response.text
    assert "event: completed" in response.text
    assert modes == ["keyword"]
    engine.dispose()


def test_wait_for_embedding_model_observes_readiness_and_cancellation():
    import asyncio

    async def verify():
        state = SimpleNamespace(embedding_status="loading")
        request = SimpleNamespace(app=SimpleNamespace(state=state))
        cancel = asyncio.Event()

        async def become_ready():
            await asyncio.sleep(0.05)
            state.embedding_status = "ready"

        asyncio.create_task(become_ready())
        assert await wait_for_embedding_model(request, cancel) is True

        state.embedding_status = "loading"
        cancel.set()
        try:
            await wait_for_embedding_model(request, cancel)
        except GenerationStopped:
            return
        raise AssertionError("Cancellation did not stop the readiness wait")

    asyncio.run(verify())


def test_await_or_stop_finishes_operation_before_aclose_on_outer_cancellation():
    import asyncio

    async def slow_generator():
        try:
            while True:
                await asyncio.sleep(10)
                yield "token"
        finally:
            await asyncio.sleep(0)

    async def verify():
        generator = slow_generator()
        iterator = generator.__aiter__()
        task = asyncio.create_task(await_or_stop(iterator.__anext__(), asyncio.Event()))
        await asyncio.sleep(0.02)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        await iterator.aclose()

    asyncio.run(verify())


def test_stream_disconnect_persists_cancelled_response_without_cleanup_error(
    monkeypatch, caplog
):
    import asyncio
    import time

    from sqlalchemy import select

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
        chat_history_max_chars=4000,
        rag_top_k=6,
        rag_max_context_chars=16000,
    )
    app.state.chat_locks = {}
    app.state.chat_generations = {}
    app.state.chat_semaphore = asyncio.Semaphore(1)
    closed = __import__("threading").Event()

    class BlockingProvider:
        async def status(self):
            return {"available": True, "model_available": True}

        async def stream(self, messages):
            try:
                yield "Partial answer "
                await asyncio.Event().wait()
                yield "never emitted"
            finally:
                closed.set()

    app.state.ollama = BlockingProvider()

    def search(payload, _request):
        return SimpleNamespace(
            results=[
                SimpleNamespace(
                    document_id=uuid4(),
                    title="leave_policy.pdf",
                    format="pdf",
                    chunks=[
                        SimpleNamespace(
                            chunk_id="chunk-1",
                            snippet="Employees receive 18 paid leave days annually.",
                            score=1.2,
                            page_start=1,
                        )
                    ],
                )
            ]
        )

    monkeypatch.setattr("app.chat.routes.execute_search", search)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        conversation = client.post("/api/v1/chat/conversations", json={}).json()
        conversation_id = UUID(conversation["id"])
        with client.stream(
            "POST",
            f"/api/v1/chat/conversations/{conversation['id']}/messages",
            json={"content": "Summarize the employee leave policy."},
        ) as response:
            assert response.status_code == 200
            for line in response.iter_lines():
                if '"stage": "writing"' in line:
                    break

    assert closed.wait(timeout=3)
    status = None
    for _ in range(50):
        with Session(engine) as session:
            rows = session.scalars(
                select(ChatMessage)
                .where(ChatMessage.conversation_id == conversation_id)
                .order_by(ChatMessage.created_at)
            ).all()
        if len(rows) >= 2 and rows[-1].status in {"cancelled", "failed", "completed"}:
            status = rows[-1].status
            break
        time.sleep(0.02)
    assert status == "cancelled"
    assert rows[-1].content == ""
    assert conversation_id not in app.state.chat_locks
    assert not any(
        "Chat response generation failed" in record.getMessage()
        or "already running" in record.getMessage()
        for record in caplog.records
    )
    engine.dispose()


def test_cancel_endpoint_stops_blocked_generation_and_persists_cancellation(
    monkeypatch,
):
    import asyncio
    import json

    from app.chat import routes as chat

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)

    async def verify():
        started = asyncio.Event()

        class Provider:
            async def status(self):
                return {"available": True, "model_available": True}

            async def stream(self, messages):
                started.set()
                await asyncio.Event().wait()
                yield "not emitted"

        app = FastAPI()
        app.state.engine = engine
        app.state.settings = SimpleNamespace(
            ai_chat_enabled=True,
            ollama_model="test",
            chat_history_max_messages=10,
            chat_history_max_chars=4000,
            rag_top_k=4,
            rag_max_context_chars=4000,
        )
        app.state.chat_locks = {}
        app.state.chat_generations = {}
        app.state.chat_semaphore = asyncio.Semaphore(1)
        app.state.embedding_status = "ready"
        app.state.ollama = Provider()
        conversation = ChatConversation(model="test")
        with Session(engine) as session:
            session.add(conversation)
            session.commit()
            conversation_id = conversation.id
        monkeypatch.setattr(
            chat,
            "execute_search",
            lambda *args, **kwargs: SimpleNamespace(
                results=[
                    SimpleNamespace(
                        document_id=uuid4(),
                        title="leave.txt",
                        format="txt",
                        chunks=[
                            SimpleNamespace(
                                chunk_id="c1",
                                snippet="Employees receive 18 leave days.",
                                full_text="Employees receive 18 leave days.",
                                score=1.0,
                                page_start=None,
                                matched_modes=["semantic"],
                            )
                        ],
                    )
                ]
            ),
        )
        request = SimpleNamespace(app=app)
        response = await chat.start_generation(
            conversation_id, "Summarize leave", request
        )
        stream = response.body_iterator
        created = await anext(stream)
        message_id = UUID(json.loads(created.split("data: ", 1)[1])["message_id"])
        while True:
            event = await anext(stream)
            if "event: generation_started" in event:
                break
        pending = asyncio.create_task(anext(stream))
        await asyncio.wait_for(started.wait(), timeout=3)
        assert chat.cancel_message(message_id, request)["status"] == "cancelling"
        cancelled = await asyncio.wait_for(pending, timeout=3)
        assert "event: cancelled" in cancelled
        await stream.aclose()
        with Session(engine) as session:
            assert session.get(ChatMessage, message_id).status == "cancelled"
        assert conversation_id not in app.state.chat_locks

    asyncio.run(verify())
    engine.dispose()


def test_recover_interrupted_generations_marks_pending_and_generating_failed():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session, session.begin():
        convo = ChatConversation(title="Interrupted", model="qwen2.5:3b")
        session.add(convo)
        session.flush()
        pending = ChatMessage(
            conversation_id=convo.id, role="assistant", content="", status="pending"
        )
        generating = ChatMessage(
            conversation_id=convo.id,
            role="assistant",
            content="Partial",
            status="generating",
        )
        completed = ChatMessage(
            conversation_id=convo.id,
            role="assistant",
            content="Done",
            status="completed",
        )
        session.add_all([pending, generating, completed])
        session.flush()
        ids = (pending.id, generating.id, completed.id)

    recovered = recover_interrupted_generations(engine)
    assert recovered == 2
    with Session(engine) as session:
        assert session.get(ChatMessage, ids[0]).status == "failed"
        assert session.get(ChatMessage, ids[1]).status == "failed"
        assert "restart" in (session.get(ChatMessage, ids[1]).error_message or "")
        assert session.get(ChatMessage, ids[2]).status == "completed"
    engine.dispose()


def test_conversation_search_escapes_sql_wildcards_and_rag_uses_full_text():
    from app.chat.routes import _source_context

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    app = FastAPI()
    app.include_router(router)
    app.state.engine = engine
    app.state.settings = SimpleNamespace(
        ai_chat_enabled=True, ollama_model="qwen2.5:3b"
    )
    app.state.chat_locks = {}
    app.state.chat_generations = {}
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.post("/api/v1/chat/conversations", json={"title": "Q4 100% policy"})
        client.post("/api/v1/chat/conversations", json={"title": "Normal chat"})
        assert (
            len(client.get("/api/v1/chat/conversations?query=%25").json()["items"]) == 1
        )
        assert (
            len(client.get("/api/v1/chat/conversations?query=_").json()["items"]) == 0
        )

    full = "First sentence. " + "Detailed clause. " * 40
    retrieval = SimpleNamespace(
        results=[
            SimpleNamespace(
                document_id=uuid4(),
                title="policy.pdf",
                format="pdf",
                chunks=[
                    SimpleNamespace(
                        chunk_id="c-1",
                        snippet="First sentence…",
                        full_text=full,
                        score=0.9,
                        page_start=2,
                    )
                ],
            )
        ]
    )
    settings = SimpleNamespace(rag_max_context_chars=8000, rag_top_k=4)
    sources, context = _source_context(retrieval, settings)
    assert len(sources[0]["source_excerpt"]) == len(full)
    assert "Detailed clause." in context[0]
    engine.dispose()
