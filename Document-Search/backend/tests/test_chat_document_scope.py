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
        response = client.post(
            f"{base}/messages",
            json={
                "content": "Compare these records",
                "mentioned_document_ids": [str(second)],
            },
        )
        assert calls[-1] == [second]
        assert client.get(f"{base}/documents").json()[0]["id"] == str(first)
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
        assert client.get(f"{base}/documents").json()[0]["id"] == str(first)
        assert (
            client.post(
                f"{base}/messages", json={"content": "What is the policy?"}
            ).status_code
            == 200
        )
        assert calls[-1] == [first]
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
