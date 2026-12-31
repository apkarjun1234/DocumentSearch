from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.chat.routes import history_for_scope, validate_scope
from app.db import Base
from app.documents.model import Document
from app.search import routes


def test_scoped_prompt_excludes_previous_assistant_content():
    history = [
        {"role": "user", "content": "Question"},
        {"role": "assistant", "content": "Previous document content"},
    ]
    assert history_for_scope(history, [uuid4()]) == history[:1]
    assert history_for_scope(history, []) == history


def test_selected_and_mentioned_scopes_do_not_leak_unselected_passages(monkeypatch):
    import asyncio

    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from sqlalchemy.pool import StaticPool

    from app.chat import routes as chat

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    first, second = uuid4(), uuid4()
    with Session(engine) as session:
        session.add_all(
            [
                Document(
                    id=first,
                    name="backup.txt",
                    format="txt",
                    size=1,
                    sha256="scope-first",
                    status="ready",
                ),
                Document(
                    id=second,
                    name="travel.txt",
                    format="txt",
                    size=1,
                    sha256="scope-second",
                    status="ready",
                ),
            ]
        )
        session.commit()
    passages = {
        first: "Backup records are retained for 90 days. UNIQUE_BACKUP_SENTINEL.",
        second: (
            "Travel claims must be submitted within 30 days. UNIQUE_TRAVEL_SENTINEL."
        ),
    }
    prompts = []

    class Provider:
        async def status(self):
            return {"available": True, "model_available": True}

        async def stream(self, messages):
            prompts.append(messages)
            if "UNIQUE_BACKUP_SENTINEL" in messages[0]["content"]:
                yield "Backup records are retained for 90 days. [S1]"
            else:
                yield "Travel claims must be submitted within 30 days. [S1]"

    def search(payload, request, *, document_ids=None, **kwargs):
        assert document_ids and len(document_ids) == 1
        document_id = document_ids[0]
        text = passages[document_id]
        return SimpleNamespace(
            results=[
                SimpleNamespace(
                    document_id=document_id,
                    title="backup.txt" if document_id == first else "travel.txt",
                    format="txt",
                    chunks=[
                        SimpleNamespace(
                            chunk_id=f"{document_id}:0",
                            snippet=text,
                            full_text=text,
                            score=0.03,
                            page_start=None,
                            matched_modes=["semantic"],
                        )
                    ],
                )
            ]
        )

    monkeypatch.setattr(chat, "execute_search", search)
    app = FastAPI()
    app.include_router(chat.router)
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
    with TestClient(app, base_url="http://127.0.0.1") as client:
        cid = client.post("/api/v1/chat/conversations", json={}).json()["id"]
        base = f"/api/v1/chat/conversations/{cid}"
        assert (
            client.put(
                f"{base}/documents", json={"document_ids": [str(first)]}
            ).status_code
            == 200
        )
        first_response = client.post(
            f"{base}/messages", json={"content": "Summarize backup records"}
        )
        assert "event: completed" in first_response.text
        second_response = client.post(
            f"{base}/messages",
            json={
                "content": "@travel.txt Summarize travel claims",
                "mentioned_document_ids": [str(second)],
            },
        )
        assert "event: completed" in second_response.text
    assert "UNIQUE_BACKUP_SENTINEL" in prompts[0][0]["content"]
    assert "UNIQUE_TRAVEL_SENTINEL" not in str(prompts[0])
    assert "UNIQUE_TRAVEL_SENTINEL" in prompts[1][0]["content"]
    assert "UNIQUE_BACKUP_SENTINEL" not in str(prompts[1])
    engine.dispose()


def test_selected_filename_mention_is_removed_only_from_search_question():
    from app.chat.routes import strip_selected_mentions

    docs = [SimpleNamespace(name="inventory.xlsx")]
    assert (
        strip_selected_mentions("@inventory.xlsx give inventory details", docs)
        == "give inventory details"
    )
    assert strip_selected_mentions("compare @other.xlsx", docs) == "compare @other.xlsx"


def test_structured_fallback_only_lists_broad_selected_rows():
    from app.chat.routes import structured_rows_fallback

    excerpt = (
        "Sheet: Inventory\nRow 1\nSKU: NX-104\nProduct: Wireless keyboard\n"
        "Stock: 42\nWarehouse: Chennai\n\nRow 2\nSKU: NX-205\n"
        "Product: USB-C dock\nStock: 17\nWarehouse: Coimbatore"
    )
    source = {
        "source_identifier": "S1",
        "document_id": uuid4(),
        "document_name": "inventory.xlsx",
        "document_format": "xlsx",
        "source_excerpt": excerpt,
        "chunk_id": "c1",
        "page_number": None,
        "section_name": None,
        "relevance_score": 0.03,
    }
    result = structured_rows_fallback("give inventory details", [source])
    assert result is not None
    answer, attribution = result
    assert "SKU: NX-104" in answer and "Product: Wireless keyboard" in answer
    assert "Stock: 17" in answer and "Warehouse: Coimbatore" in answer
    assert attribution["attribution_status"] == "extractive"
    assert attribution["used_sources"][0]["source_excerpt"] == excerpt
    assert attribution["document_sources"][0]["contribution_percentage"] == 100.0
    assert structured_rows_fallback("Which item has lowest stock?", [source]) is None
    warehouse = structured_rows_fallback(
        "warehouse details", [source], require_query_match=True
    )
    assert warehouse is not None
    warehouse_answer, warehouse_attribution = warehouse
    assert "Warehouse: Chennai" in warehouse_answer
    assert "Warehouse: Coimbatore" in warehouse_answer
    assert (
        warehouse_attribution["document_sources"][0]["document_id"]
        == source["document_id"]
    )
    assert (
        structured_rows_fallback(
            "warehouse details",
            [
                {
                    **source,
                    "source_excerpt": "Row 1\nProduct: Keyboard\nPrice: 10",
                }
            ],
        )
        is None
    )
    truncated = {
        **source,
        "_excerpt_truncated": True,
        "source_excerpt": "Row 1\nSKU: A1\nWarehouse: Chen",
    }
    assert structured_rows_fallback("warehouse details", [truncated]) is None
    unscoped = structured_rows_fallback(
        "give inventory details", [source], require_query_match=True
    )
    assert unscoped is not None
    unrelated = {
        **source,
        "document_id": uuid4(),
        "document_name": "payroll.xlsx",
        "source_excerpt": "Sheet: Payroll\nRow 1\nName: Alex\nSalary: 50",
    }
    assert (
        structured_rows_fallback(
            "give inventory details", [unrelated], require_query_match=True
        )
        is None
    )
    assert (
        structured_rows_fallback("give details", [source], require_query_match=True)
        is None
    )


def test_mentioned_spreadsheet_can_return_exact_rows_when_model_is_unverified(
    monkeypatch,
):
    import asyncio

    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from sqlalchemy.pool import StaticPool

    from app.chat import routes as chat

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    document_id = uuid4()
    with Session(engine) as session, session.begin():
        session.add(
            Document(
                id=document_id,
                name="inventory.xlsx",
                format="xlsx",
                size=1,
                sha256="inventory",
                status="ready",
            )
        )
    app = FastAPI()
    app.include_router(chat.router)
    app.state.engine = engine
    app.state.settings = SimpleNamespace(
        ai_chat_enabled=True,
        ollama_model="test",
        chat_history_max_messages=10,
        chat_history_max_chars=4000,
        rag_top_k=4,
        rag_max_context_chars=8000,
    )
    app.state.chat_locks = {}
    app.state.chat_generations = {}
    app.state.chat_semaphore = asyncio.Semaphore(1)
    app.state.embedding_status = "ready"
    excerpt = (
        "Sheet: Inventory\nRow 1\nSKU: NX-104\nProduct: Wireless keyboard\n"
        "Stock: 42\nWarehouse: Chennai\n\nRow 2\nSKU: NX-205\n"
        "Product: USB-C dock\nStock: 17\nWarehouse: Coimbatore"
    )

    class Provider:
        async def status(self):
            return {"available": True, "model_available": True}

        async def stream(self, messages):
            assert messages[-1]["content"] in {
                "give inventory details",
                "warehouse details",
            }
            yield "The inventory has 999 fictional items [S1]."

    app.state.ollama = Provider()

    def search(payload, _request, *, document_ids=None, **_kwargs):
        assert payload.query in {"give inventory details", "warehouse details"}
        assert document_ids is None or document_ids == [document_id]
        return SimpleNamespace(
            results=[
                SimpleNamespace(
                    document_id=document_id,
                    title="inventory.xlsx",
                    format="xlsx",
                    chunks=[
                        SimpleNamespace(
                            chunk_id="inventory:0",
                            snippet=excerpt,
                            full_text=excerpt,
                            score=0.03,
                            page_start=None,
                            matched_modes=["semantic"],
                        )
                    ],
                )
            ]
        )

    monkeypatch.setattr(chat, "execute_search", search)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        cid = client.post("/api/v1/chat/conversations", json={}).json()["id"]
        response = client.post(
            f"/api/v1/chat/conversations/{cid}/messages",
            json={
                "content": "@inventory.xlsx give inventory details",
                "mentioned_document_ids": [str(document_id)],
            },
        )
        messages = client.get(f"/api/v1/chat/conversations/{cid}/messages").json()[
            "items"
        ]
        unscoped_id = client.post("/api/v1/chat/conversations", json={}).json()["id"]
        unscoped_response = client.post(
            f"/api/v1/chat/conversations/{unscoped_id}/messages",
            json={"content": "give inventory details"},
        )
        unscoped_messages = client.get(
            f"/api/v1/chat/conversations/{unscoped_id}/messages"
        ).json()["items"]
        for scoped in (False, True):
            warehouse_id = client.post("/api/v1/chat/conversations", json={}).json()[
                "id"
            ]
            payload = {"content": "warehouse details"}
            if scoped:
                payload = {
                    "content": "@inventory.xlsx warehouse details",
                    "mentioned_document_ids": [str(document_id)],
                }
            result = client.post(
                f"/api/v1/chat/conversations/{warehouse_id}/messages", json=payload
            )
            assert "event: completed" in result.text
            warehouse_message = client.get(
                f"/api/v1/chat/conversations/{warehouse_id}/messages"
            ).json()["items"][-1]
            assert "Warehouse: Chennai" in warehouse_message["content"]
            assert warehouse_message["sources"][0]["document_id"] == str(document_id)
    assert "event: completed" in response.text
    assert "999 fictional" not in response.text
    assert messages[-2]["content"] == "@inventory.xlsx give inventory details"
    answer = messages[-1]
    assert "SKU: NX-104" in answer["content"] and "Stock: 42" in answer["content"]
    assert "SKU: NX-205" in answer["content"] and "Stock: 17" in answer["content"]
    assert answer["attribution_status"] == "extractive"
    assert answer["sources"][0]["document_id"] == str(document_id)
    assert answer["sources"][0]["source_excerpt"] == excerpt
    assert "event: completed" in unscoped_response.text
    unscoped_answer = unscoped_messages[-1]
    assert unscoped_answer["content"] == answer["content"]
    assert unscoped_answer["attribution_status"] == "extractive"
    assert unscoped_answer["sources"][0]["document_id"] == str(document_id)
    engine.dispose()


def test_completion_does_not_clear_a_selection_changed_during_generation():
    import time

    from app.chat.model import ChatConversation, ChatConversationDocument, ChatMessage
    from app.chat.routes import persist_terminal_message

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    conversation_id, message_id, previous, current = (uuid4() for _ in range(4))
    with Session(engine) as session:
        session.add_all(
            [
                ChatConversation(id=conversation_id, model="test"),
                ChatMessage(
                    id=message_id,
                    conversation_id=conversation_id,
                    role="assistant",
                    content="",
                    status="generating",
                ),
                ChatConversationDocument(
                    conversation_id=conversation_id,
                    document_id=current,
                    document_name="new.txt",
                ),
            ]
        )
        session.commit()
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(engine=engine)))
    persist_terminal_message(
        request,
        message_id=message_id,
        conversation_id=conversation_id,
        content="Done",
        status_value="completed",
        model="test",
        started=time.perf_counter(),
        sources=[],
        clear_selection=[previous],
    )
    with Session(engine) as session:
        assert (
            session.get(ChatConversationDocument, (conversation_id, current))
            is not None
        )


def test_scoped_search_filters_both_retrieval_branches_before_ranking(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    selected, other = uuid4(), uuid4()
    with Session(engine) as session:
        session.add_all(
            [
                Document(
                    id=selected,
                    name="one.txt",
                    format="txt",
                    size=1,
                    sha256="1",
                    status="ready",
                ),
                Document(
                    id=other,
                    name="two.txt",
                    format="txt",
                    size=1,
                    sha256="2",
                    status="ready",
                ),
            ]
        )
        session.commit()

    class Client:
        indices = SimpleNamespace(exists=lambda **_: True)

        def __init__(self):
            self.bodies = []
            self.hits = []

        def search(self, **kwargs):
            self.bodies.append(kwargs["body"])
            return {"hits": {"hits": self.hits}}

    class Model:
        max_seq_length = 512
        tokenizer = staticmethod(lambda *args, **kwargs: {"input_ids": [1]})
        encode = staticmethod(
            lambda *args, **kwargs: SimpleNamespace(tolist=lambda: [0.1])
        )

    client = Client()
    monkeypatch.setattr(routes, "embedding_model", lambda: Model())
    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(
                engine=engine,
                embedding_status="ready",
                search_client=client,
                settings=SimpleNamespace(
                    opensearch_documents_index="test",
                    search_candidate_limit=10,
                    search_semantic_min_score=0.7,
                    search_rerank_enabled=False,
                ),
            )
        )
    )
    result = routes.execute_search(
        routes.SearchRequest(query="test"), request, document_ids=[selected]
    )
    assert result.results == []
    assert len(client.bodies) == 2
    assert client.bodies[0]["query"]["bool"]["filter"][0] == {
        "terms": {"document_id": [str(selected)]}
    }
    assert client.bodies[1]["query"]["knn"]["embedding"]["filter"] == {
        "terms": {"document_id": [str(selected)]}
    }
    client.hits = [
        {
            "_id": str(document_id),
            "_score": 1.0,
            "_source": {
                "document_id": str(document_id),
                "chunk_id": str(document_id),
                "text": "test passage",
                "page_start": None,
                "page_end": None,
                "char_start": 0,
                "char_end": 12,
            },
        }
        for document_id in (selected, other)
    ]
    for mode in ("keyword", "semantic", "hybrid"):
        client.bodies.clear()
        scoped = routes.execute_search(
            routes.SearchRequest(query="test", mode=mode),
            request,
            document_ids=[selected],
        )
        assert [result.document_id for result in scoped.results] == [selected]
        for body in client.bodies:
            clause = body["query"]
            applied = (
                clause["bool"]["filter"][0]
                if "bool" in clause
                else clause["knn"]["embedding"]["filter"]
            )
            assert applied == {"terms": {"document_id": [str(selected)]}}
    global_result = routes.execute_search(routes.SearchRequest(query="test"), request)
    assert {item.document_id for item in global_result.results} == {selected, other}
    multiple = routes.execute_search(
        routes.SearchRequest(query="test"), request, document_ids=[selected, other]
    )
    assert {item.document_id for item in multiple.results} == {selected, other}
    with Session(engine) as session:
        with pytest.raises(HTTPException):
            validate_scope(session, [selected, uuid4()])


def test_conversation_scope_mentions_retries_and_deleted_document(monkeypatch):
    import asyncio

    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from sqlalchemy.pool import StaticPool

    from app.chat import routes as chat

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    first, second = uuid4(), uuid4()
    with Session(engine) as session:
        session.add_all(
            [
                Document(
                    id=first,
                    name="same.txt",
                    format="txt",
                    size=1,
                    sha256="first",
                    status="ready",
                ),
                Document(
                    id=second,
                    name="same.txt",
                    format="txt",
                    size=1,
                    sha256="second",
                    status="ready",
                ),
            ]
        )
        session.commit()

    app = FastAPI()
    app.include_router(chat.router)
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

    class Provider:
        async def status(self):
            return {"available": True, "model_available": True}

    app.state.ollama = Provider()
    calls = []

    def search(
        payload,
        request,
        *,
        include_full_text=False,
        strict_keyword=False,
        document_ids=None,
    ):
        calls.append(document_ids)
        return SimpleNamespace(results=[])

    monkeypatch.setattr(chat, "execute_search", search)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        conversation = client.post("/api/v1/chat/conversations", json={}).json()["id"]
        base = f"/api/v1/chat/conversations/{conversation}"
        assert (
            client.post(
                f"{base}/messages", json={"content": "What is the policy?"}
            ).status_code
            == 200
        )
        assert calls[-1] is None
        assert (
            client.put(
                f"{base}/documents", json={"document_ids": [str(first)]}
            ).status_code
            == 200
        )
        assert client.get(f"{base}/documents").json()[0]["id"] == str(first)
        response = client.post(
            f"{base}/messages", json={"content": "What is the policy?"}
        )
        assert calls[-1] == [first]
        assert "selected documents" in response.text
        assert '"attribution_status": "no_results"' in response.text
        assert (
            client.get(f"{base}/messages").json()["items"][-1]["attribution_status"]
            == "no_results"
        )
        assert client.get(f"{base}/documents").json() == []
        history = client.get(f"{base}/messages").json()["items"]
        assert history[-1]["scope_documents"][0]["document_id"] == str(first)
        assert (
            client.put(
                f"{base}/documents", json={"document_ids": [str(first)]}
            ).status_code
            == 200
        )
        response = client.post(
            f"{base}/messages",
            json={
                "content": "Compare these records",
                "mentioned_document_ids": [str(second)],
            },
        )
        assert calls[-1] == [second]
        assert client.get(f"{base}/documents").json() == []
        history = client.get(f"{base}/messages").json()["items"]
        assert history[-2]["scope_documents"][0]["document_id"] == str(second)
        assistant_id = history[-1]["id"]
        assert (
            client.post(f"/api/v1/chat/messages/{assistant_id}/regenerate").status_code
            == 200
        )
        assert calls[-1] == [second]
        assert (
            client.post(
                f"{base}/messages",
                json={
                    "content": "Compare records",
                    "mentioned_document_ids": [str(first), str(second)],
                },
            ).status_code
            == 200
        )
        assert set(calls[-1]) == {first, second}
        assert client.get(f"{base}/documents").json() == []
        assert (
            client.put(
                f"{base}/documents", json={"document_ids": [str(first)]}
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"{base}/messages", json={"content": "What is the policy?"}
            ).status_code
            == 200
        )
        assert calls[-1] == [first]
        assert client.get(f"{base}/documents").json() == []
        assert (
            client.put(
                f"{base}/documents", json={"document_ids": [str(first)]}
            ).status_code
            == 200
        )

        def failed_search(*args, **kwargs):
            raise RuntimeError("Search unavailable")

        monkeypatch.setattr(chat, "execute_search", failed_search)
        failed = client.post(
            f"{base}/messages", json={"content": "What is the policy?"}
        )
        assert "event: failed" in failed.text
        assert client.get(f"{base}/documents").json()[0]["id"] == str(first)
        monkeypatch.setattr(chat, "execute_search", search)
        with Session(engine) as session:
            session.delete(session.get(Document, first))
            session.commit()
        assert client.get(f"{base}/documents").json()[0]["status"] == "deleted"
        before = len(calls)
        assert (
            client.post(
                f"{base}/messages", json={"content": "What is the policy?"}
            ).status_code
            == 422
        )
        assert len(calls) == before
        assert (
            client.put(f"{base}/documents", json={"document_ids": []}).status_code
            == 200
        )
        assert (
            client.post(
                f"{base}/messages", json={"content": "What is the policy?"}
            ).status_code
            == 200
        )
        assert calls[-1] is None
