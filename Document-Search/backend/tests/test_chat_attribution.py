from types import SimpleNamespace
from uuid import UUID, uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.chat.attribution import compute_evidence_attribution, group_document_sources
from app.chat.model import ChatMessage, ChatMessageSource
from app.chat.routes import (
    _source_context,
    is_follow_up_question,
    retrieval_query,
    router,
)
from app.db import Base
from app.search.routes import extract_content_terms, keyword_query


def _make_source(
    sid: str,
    doc_id,
    name: str,
    excerpt: str,
    score: float = 0.03,
    page: int | None = 1,
    chunk_id: str | None = None,
    fmt: str = "pdf",
) -> dict:
    return {
        "source_identifier": sid,
        "document_id": doc_id,
        "document_name": name,
        "document_format": fmt,
        "page_number": page,
        "section_name": None,
        "chunk_id": chunk_id or f"{doc_id}:{sid}",
        "source_excerpt": excerpt,
        "relevance_score": score,
        "contribution_percentage": None,
    }


def test_strict_keyword_query_removes_stopwords_and_rag_filler():
    assert extract_content_terms(
        "What is the quantum physics of black holes?", strip_rag_filler=True
    ) == ["quantum", "physics", "black", "holes"]
    clause = keyword_query(
        "What is the backup retention policy?", strict_content_terms=True
    )
    assert clause is not None
    mm = clause["bool"]["should"][0]["multi_match"]
    assert mm["query"] == "backup retention policy"
    assert mm["minimum_should_match"] == "2"

    # Stopword-only query yields no BM25 query clause.
    assert keyword_query("what is it?", strict_content_terms=True) is None


def test_unrelated_questions_do_not_inherit_previous_conversation_context():
    history = [{"role": "user", "content": "Summarize the employee leave policy."}]

    # Independent short questions must NOT inherit the previous turn.
    assert is_follow_up_question("Tell me about Project Atlas") is False
    assert (
        retrieval_query("Tell me about Project Atlas", history)
        == "Tell me about Project Atlas"
    )
    assert (
        retrieval_query("What are the travel expense limits?", history)
        == "What are the travel expense limits?"
    )
    assert (
        retrieval_query("Which documents describe data security?", history)
        == "Which documents describe data security?"
    )
    assert (
        retrieval_query("Why is encryption required?", history)
        == "Why is encryption required?"
    )
    assert (
        retrieval_query("When is travel approved?", history)
        == "When is travel approved?"
    )

    # Genuine follow-ups DO carry prior context.
    assert (
        is_follow_up_question("How many days can be carried forward from it?") is True
    )
    merged = retrieval_query("Tell me more about it", history)
    assert "employee leave policy" in merged.casefold()
    assert "tell me more about it" in merged.casefold()


def test_rag_source_context_filters_weak_keyword_hits_and_diversifies_documents():
    doc_a = uuid4()
    doc_b = uuid4()
    doc_noise = uuid4()
    settings = SimpleNamespace(rag_top_k=3, rag_max_context_chars=8000)

    retrieval = SimpleNamespace(
        results=[
            SimpleNamespace(
                document_id=doc_a,
                title="leave_policy.pdf",
                format="pdf",
                chunks=[
                    SimpleNamespace(
                        chunk_id="a:0",
                        snippet="18 paid leave days.",
                        full_text="Employees receive 18 paid leave days annually under the leave policy.",
                        score=0.032,
                        page_start=1,
                        matched_modes=["keyword", "semantic"],
                    ),
                    SimpleNamespace(
                        chunk_id="a:1",
                        snippet="Carry forward.",
                        full_text="Unused leave policy balance can carry forward up to 5 days.",
                        score=0.031,
                        page_start=2,
                        matched_modes=["keyword", "semantic"],
                    ),
                ],
            ),
            SimpleNamespace(
                document_id=doc_noise,
                title="facilities.html",
                format="html",
                chunks=[
                    SimpleNamespace(
                        chunk_id="n:0",
                        snippet="Office policy.",
                        full_text="Badge policy applies at the front desk.",
                        score=0.016,
                        page_start=None,
                        matched_modes=["keyword"],
                    )
                ],
            ),
            SimpleNamespace(
                document_id=doc_b,
                title="hr_handbook.pdf",
                format="pdf",
                chunks=[
                    SimpleNamespace(
                        chunk_id="b:0",
                        snippet="Casual leave.",
                        full_text="Staff get 12 casual leave days per year.",
                        score=0.015,
                        page_start=3,
                        matched_modes=["semantic"],
                    )
                ],
            ),
        ]
    )

    sources, _context = _source_context(
        retrieval, settings, query="What is the employee leave policy?"
    )
    # Weak keyword-only noise is excluded and ranking is preserved.
    assert [s["document_name"] for s in sources] == [
        "leave_policy.pdf",
        "leave_policy.pdf",
        "hr_handbook.pdf",
    ]


def test_attribution_multiple_documents_normalizes_to_100_and_excludes_unused():
    doc_emp = uuid4()
    doc_tech = uuid4()
    doc_proj = uuid4()
    doc_unused = uuid4()

    sources = [
        _make_source(
            "S1",
            doc_emp,
            "Employee_Policy.pdf",
            "Employees receive 18 paid leave days annually and may carry forward 5 days.",
            score=0.01,  # Deliberately lower retrieval score to prove attribution isn't score-only.
            page=1,
        ),
        _make_source(
            "S2",
            doc_tech,
            "Technical_Guide.docx",
            "API requests require TLS 1.3 encryption and rotating bearer tokens.",
            score=0.99,
            page=4,
            fmt="docx",
        ),
        _make_source(
            "S3",
            doc_proj,
            "Project_Document.pdf",
            "Release milestone Q3 targets 99.9% uptime across regional clusters.",
            score=0.50,
            page=2,
        ),
        _make_source(
            "S4",
            doc_unused,
            "Irrelevant_File.txt",
            "Cafeteria menu serves sandwiches on Fridays.",
            score=0.80,
            page=None,
            fmt="txt",
        ),
    ]

    answer = (
        "Employees receive 18 paid leave days annually and can carry forward up to 5 days [S1]. "
        "API requests require TLS 1.3 encryption [S2]. "
        "The Q3 milestone targets 99.9% uptime [S3]."
    )
    result = compute_evidence_attribution(answer, sources)

    assert result["attribution_status"] == "available"
    assert result["total_contribution"] == 100.0
    doc_names = [d["document_name"] for d in result["document_sources"]]
    assert "Irrelevant_File.txt" not in doc_names
    assert set(doc_names) == {
        "Employee_Policy.pdf",
        "Technical_Guide.docx",
        "Project_Document.pdf",
    }
    doc_total = round(
        sum(d["contribution_percentage"] for d in result["document_sources"]), 1
    )
    assert doc_total == 100.0
    # Employee_Policy.pdf has the most supported factual claim text despite the lowest retrieval score.
    by_name = {
        d["document_name"]: d["contribution_percentage"]
        for d in result["document_sources"]
    }
    assert by_name["Employee_Policy.pdf"] > by_name["Technical_Guide.docx"]


def test_attribution_groups_multiple_chunks_from_same_document_without_duplicating():
    doc_a = uuid4()
    doc_b = uuid4()
    sources = [
        _make_source(
            "S1",
            doc_a,
            "Policy.pdf",
            "Annual leave is 18 paid days.",
            page=1,
            chunk_id="a:0",
        ),
        _make_source(
            "S2",
            doc_a,
            "Policy.pdf",
            "Carry forward limit is 5 unused days.",
            page=2,
            chunk_id="a:1",
        ),
        _make_source(
            "S3",
            doc_b,
            "Travel.pdf",
            "Hotel cap is $200 per night.",
            page=3,
            chunk_id="b:0",
        ),
    ]
    answer = (
        "Annual leave is 18 paid days [S1]. "
        "Carry forward limit is 5 unused days [S2]. "
        "Hotel cap is $200 per night [S3]."
    )
    result = compute_evidence_attribution(answer, sources)

    assert len(result["document_sources"]) == 2
    policy_entry = next(
        d for d in result["document_sources"] if d["document_name"] == "Policy.pdf"
    )
    assert policy_entry["chunk_ids"] == ["a:0", "a:1"]
    assert policy_entry["page_numbers"] == [1, 2]
    assert len(policy_entry["snippets"]) == 2
    # Chunk percentages sum to 100.0 (never double-counting the document share).
    assert (
        round(sum(s["contribution_percentage"] for s in result["used_sources"]), 1)
        == 100.0
    )
    assert (
        round(sum(d["contribution_percentage"] for d in result["document_sources"]), 1)
        == 100.0
    )


def test_attribution_single_source_is_100_and_uncited_is_unavailable():
    doc = uuid4()
    sources = [
        _make_source("S1", doc, "Only.pdf", "Backup retention is 30 days.", page=1)
    ]

    single = compute_evidence_attribution("Backup retention is 30 days [S1].", sources)
    assert single["attribution_status"] == "available"
    assert single["total_contribution"] == 100.0
    assert single["document_sources"][0]["contribution_percentage"] == 100.0

    uncited = compute_evidence_attribution("Backup retention is 30 days.", sources)
    assert uncited["attribution_status"] == "available"
    assert uncited["document_sources"][0]["contribution_percentage"] == 100.0

    wrong = compute_evidence_attribution(
        "The cafeteria serves sandwiches [S1].", sources
    )
    assert wrong["attribution_status"] == "unavailable"
    contradiction = compute_evidence_attribution(
        "Backup retention is 90 days [S1].", sources
    )
    assert contradiction["attribution_status"] == "unavailable"


def test_uncited_claims_match_evidence_without_attributing_unrelated_documents():
    sources = [
        _make_source(
            "S1", uuid4(), "Leave.pdf", "Employees receive 18 paid leave days annually."
        ),
        _make_source(
            "S2",
            uuid4(),
            "Travel.pdf",
            "Hotel reimbursement is capped at 200 dollars per night.",
        ),
        _make_source(
            "S3", uuid4(), "Other.pdf", "The cafeteria serves sandwiches on Fridays."
        ),
    ]
    result = compute_evidence_attribution(
        "Employees receive 18 paid leave days annually. "
        "Hotel reimbursement is capped at 200 dollars per night.",
        sources,
    )
    assert {doc["document_name"] for doc in result["document_sources"]} == {
        "Leave.pdf",
        "Travel.pdf",
    }
    assert (
        sum(doc["contribution_percentage"] for doc in result["document_sources"])
        == 100.0
    )


def test_uncited_ambiguous_or_contradictory_claim_is_not_attributed():
    sources = [
        _make_source("S1", uuid4(), "One.pdf", "Backup retention is 30 days."),
        _make_source("S2", uuid4(), "Two.pdf", "Backup retention is 30 days."),
    ]
    assert (
        compute_evidence_attribution("Backup retention is 30 days.", sources)[
            "attribution_status"
        ]
        == "unavailable"
    )
    assert (
        compute_evidence_attribution("Backup retention is 90 days.", sources)[
            "attribution_status"
        ]
        == "unavailable"
    )
    assert (
        compute_evidence_attribution("Backup retention is not 30 days.", sources[:1])[
            "attribution_status"
        ]
        == "unavailable"
    )


def test_inventory_filename_is_not_evidence_of_document_content():
    inventory = _make_source(
        "S2",
        uuid4(),
        "inventory.xlsx",
        "Row 13\nDocument Name: security_policy.docx\nDocument Type: DOCX\n"
        "Date Created: 2026-12-10\nRow 14\nDocument Name: leave_policy.pdf",
    )
    result = compute_evidence_attribution(
        "security_policy.docx describes data security (Row 13 in [S2] document).",
        [inventory],
    )
    assert result["attribution_status"] == "unavailable"
    assert result["document_sources"] == []


def test_inventory_is_excluded_from_content_questions_but_available_for_inventory():
    inventory = SimpleNamespace(
        document_id=uuid4(),
        title="inventory.xlsx",
        format="xlsx",
        chunks=[
            SimpleNamespace(
                chunk_id="inventory:0",
                snippet="Document Name: security_policy.docx\n"
                "Document Name: leave_policy.pdf",
                score=1.0,
                page_start=None,
            )
        ],
    )
    settings = SimpleNamespace(rag_top_k=3, rag_max_context_chars=4000)
    retrieval = SimpleNamespace(results=[inventory])
    assert (
        _source_context(retrieval, settings, "Which documents describe security?")[0]
        == []
    )
    assert len(_source_context(retrieval, settings, "Show the file inventory")[0]) == 1


def test_partial_attribution_warns_when_a_claim_has_no_supported_source():
    source = _make_source("S1", uuid4(), "policy.pdf", "Backup retention is 30 days.")
    result = compute_evidence_attribution(
        "Backup retention is 30 days [S1]. The office closes on Friday [S3].",
        [source],
    )
    assert result["attribution_status"] == "partial"
    assert result["document_sources"][0]["contribution_percentage"] == 100.0


def test_persisted_attribution_is_isolated_per_message_and_reloaded(monkeypatch):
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
        ollama_model="qwen2.5:3b",
        chat_history_max_messages=10,
        chat_history_max_chars=4000,
        rag_top_k=4,
        rag_max_context_chars=8000,
    )
    app.state.chat_locks = {}
    app.state.chat_generations = {}
    app.state.chat_semaphore = asyncio.Semaphore(1)
    app.state.embedding_status = "ready"

    doc_leave, doc_travel, doc_noise = uuid4(), uuid4(), uuid4()
    turn_state = {"count": 0}

    class Provider:
        async def status(self):
            return {"available": True, "model_available": True}

        async def stream(self, _messages):
            turn_state["count"] += 1
            if turn_state["count"] == 1:
                yield "Employees receive 18 paid leave days annually [S1]."
            else:
                yield "Domestic hotel reimbursement is capped at $200 per night [S1]."

    app.state.ollama = Provider()

    def search(payload, _request, **_kwargs):
        if "leave" in payload.query.casefold():
            return SimpleNamespace(
                results=[
                    SimpleNamespace(
                        document_id=doc_leave,
                        title="leave_policy.pdf",
                        format="pdf",
                        chunks=[
                            SimpleNamespace(
                                chunk_id="l:0",
                                snippet="18 paid leave days.",
                                full_text="Employees receive 18 paid leave days annually.",
                                score=0.032,
                                page_start=1,
                                matched_modes=["keyword", "semantic"],
                            )
                        ],
                    ),
                    SimpleNamespace(
                        document_id=doc_noise,
                        title="unused.txt",
                        format="txt",
                        chunks=[
                            SimpleNamespace(
                                chunk_id="u:0",
                                snippet="Unrelated leave note.",
                                full_text="Unrelated leave note for contractors.",
                                score=0.02,
                                page_start=None,
                                matched_modes=["semantic"],
                            )
                        ],
                    ),
                ]
            )
        return SimpleNamespace(
            results=[
                SimpleNamespace(
                    document_id=doc_travel,
                    title="travel_policy.pdf",
                    format="pdf",
                    chunks=[
                        SimpleNamespace(
                            chunk_id="t:0",
                            snippet="Hotel cap $200.",
                            full_text="Domestic hotel reimbursement is capped at $200 per night.",
                            score=0.031,
                            page_start=2,
                            matched_modes=["keyword", "semantic"],
                        )
                    ],
                )
            ]
        )

    monkeypatch.setattr("app.chat.routes.execute_search", search)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        cid = client.post("/api/v1/chat/conversations", json={}).json()["id"]
        r1 = client.post(
            f"/api/v1/chat/conversations/{cid}/messages",
            json={"content": "What is the employee leave policy?"},
        )
        r2 = client.post(
            f"/api/v1/chat/conversations/{cid}/messages",
            json={"content": "What are the travel expense limits?"},
        )
        details = client.get(f"/api/v1/chat/conversations/{cid}").json()

    assert "event: completed" in r1.text
    assert "event: completed" in r2.text
    assistants = [m for m in details["messages"] if m["role"] == "assistant"]
    assert len(assistants) == 2

    m1, m2 = assistants
    assert m1["attribution_status"] == "available"
    assert m1["total_contribution"] == 100.0
    assert [d["document_name"] for d in m1["document_sources"]] == ["leave_policy.pdf"]
    assert m1["document_sources"][0]["contribution_percentage"] == 100.0
    assert m1["sources"][0]["contribution_percentage"] == 100.0

    # Second message keeps only travel_policy.pdf; first message retains its own sources.
    assert m2["attribution_status"] == "available"
    assert [d["document_name"] for d in m2["document_sources"]] == ["travel_policy.pdf"]
    assert m2["document_sources"][0]["contribution_percentage"] == 100.0

    # Legacy DB rows without attribution still serialize safely into grouped documents.
    with Session(engine) as session:
        stored = session.get(ChatMessage, UUID(m1["id"]))
        assert stored is not None
        assert stored.total_contribution == 100.0
        assert stored.attribution_status == "available"
        src = session.query(ChatMessageSource).filter_by(message_id=stored.id).first()
        assert src is not None
        assert src.contribution_percentage == 100.0
    engine.dispose()


def test_group_document_sources_handles_legacy_null_percentages():
    doc = uuid4()
    grouped = group_document_sources(
        [
            _make_source(
                "S1", doc, "Legacy.pdf", "Excerpt 1", score=0.03, page=1, chunk_id="l:0"
            ),
            _make_source(
                "S2", doc, "Legacy.pdf", "Excerpt 2", score=0.02, page=2, chunk_id="l:1"
            ),
        ]
    )
    assert len(grouped) == 1
    assert grouped[0]["contribution_percentage"] is None
    assert grouped[0]["chunk_ids"] == ["l:0", "l:1"]
    assert grouped[0]["page_numbers"] == [1, 2]
