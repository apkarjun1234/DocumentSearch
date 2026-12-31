from types import SimpleNamespace
from uuid import UUID, uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.chat.attribution import (
    compute_evidence_attribution,
    group_document_sources,
    supported_claim_answer,
)
from app.chat.model import ChatMessage, ChatMessageSource
from app.chat.routes import (
    _source_context,
    extractive_fallback,
    is_follow_up_question,
    is_policy_listing_question,
    policy_filename_answer,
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


def test_pdf_inventory_is_excluded_from_normal_retrieval():
    inventory = SimpleNamespace(
        document_id=uuid4(),
        title="export.pdf",
        format="pdf",
        chunks=[
            SimpleNamespace(
                chunk_id="export:1",
                score=0.1,
                page_start=1,
                snippet=(
                    "leave_policy.pdf, File Size = 1767 bytes. "
                    "security_policy.docx, Status = Ready."
                ),
            )
        ],
    )
    settings = SimpleNamespace(rag_top_k=3, rag_max_context_chars=4000)
    assert (
        _source_context(
            SimpleNamespace(results=[inventory]), settings, "Summarize policies"
        )[0]
        == []
    )
    assert _source_context(
        SimpleNamespace(results=[inventory]), settings, "Show file inventory"
    )[0]


def test_extractive_fallback_combines_complete_source_sentences():
    source = _make_source(
        "S1",
        uuid4(),
        "textiles.html",
        "Textiles report\nWater recovery reached 96.4 percent in 2026. "
        "The facility reduced groundwater extraction by 410 million liters. "
        "This final sentence was cut",
    )
    result = extractive_fallback("Textiles", [source])
    assert result is not None
    content, attribution = result
    assert "Water recovery reached 96.4 percent in 2026." in content
    assert "facility reduced groundwater extraction" in content
    assert "final sentence was cut" not in content
    assert "couldn't verify" not in content and "textiles.html" not in content
    assert attribution["attribution_status"] == "extractive"
    assert attribution["document_sources"][0]["contribution_percentage"] == 100.0
    assert extractive_fallback("normal glucose range", [source]) is None


def test_copied_search_results_do_not_obscure_original_document_attribution():
    from app.chat.routes import is_search_export_excerpt

    assert is_search_export_excerpt(
        "leave_policy.pdfPage 1 · Hybrid match\nMatched passage1.7 KB"
    )
    settings = SimpleNamespace(rag_top_k=4, rag_max_context_chars=8000)
    leave = "Employees receive 18 paid leave days annually. Unused leave may be carried forward up to 5 days."
    apex = "Employees accrue 1.75 days per completed month of service, totaling 21 days annually."
    exported = (
        "2 documents found. 3 matching passages. Preview passage. "
        "leave_policy.pdf\n" + leave
    )

    def result(name, fmt, content, chunk):
        return SimpleNamespace(
            document_id=uuid4(),
            title=name,
            format=fmt,
            chunks=[
                SimpleNamespace(
                    chunk_id=chunk,
                    snippet=content,
                    full_text=content,
                    score=0.03,
                    page_start=1,
                    matched_modes=["semantic"],
                )
            ],
        )

    retrieval = SimpleNamespace(
        results=[
            result("leave_policy.pdf", "pdf", leave, "leave:1"),
            result("apex_policy.pdf", "pdf", apex, "apex:1"),
            result("search_documents.html", "html", exported, "export:1"),
        ]
    )
    sources, _ = _source_context(retrieval, settings, "employees leave")
    assert [source["document_name"] for source in sources] == [
        "leave_policy.pdf",
        "apex_policy.pdf",
    ]
    attribution = compute_evidence_attribution(
        "Employees receive 18 paid leave days annually. "
        "Unused leave may be carried forward up to 5 days. "
        "Employees accrue 1.75 days per completed month of service, totaling 21 days annually.",
        sources,
    )
    assert {source["document_name"] for source in attribution["document_sources"]} == {
        "leave_policy.pdf",
        "apex_policy.pdf",
    }
    assert (
        sum(
            source["contribution_percentage"]
            for source in attribution["document_sources"]
        )
        == 100
    )
    assert (
        _source_context(retrieval, settings, "show search results")[0][-1][
            "document_name"
        ]
        == "search_documents.html"
    )


def test_leading_citations_and_combined_adjacent_evidence_are_attributed():
    leave_id, apex_id = uuid4(), uuid4()
    sources = [
        _make_source(
            "S1",
            leave_id,
            "leave_policy.pdf",
            "Employees receive 18 paid leave days annually. Unused leave may be carried forward up to 5 days.",
        ),
        _make_source(
            "S2",
            apex_id,
            "apex.pdf",
            "Employees accrue 1.75 days per month, totaling 21 days annually.",
        ),
        _make_source(
            "S3",
            apex_id,
            "apex.pdf",
            "Effective from April 1, 2026, all leave requests must be logged 72 hours in advance.",
        ),
    ]
    answer = (
        "The document provides information about employee leave policies. "
        "[S1] states that employees receive 18 paid leave days annually, with "
        "unused leave allowed to be carried forward up to 5 days. "
        "[S2] mentions that employees accrue 1.75 days per month, totaling 21 days annually. "
        "[S3] specifies that leave requests must be logged 72 hours in advance, effective from April 1, 2026."
    )
    result = compute_evidence_attribution(answer, sources)
    assert {doc["document_name"] for doc in result["document_sources"]} == {
        "leave_policy.pdf",
        "apex.pdf",
    }
    assert {item["source_identifier"] for item in result["used_sources"]} == {
        "S1",
        "S2",
        "S3",
    }
    assert (
        sum(doc["contribution_percentage"] for doc in result["document_sources"]) == 100
    )
    assert result["attribution_status"] == "partial"


def test_adjacent_evidence_does_not_support_wrong_or_negated_numbers():
    source = _make_source(
        "S1",
        uuid4(),
        "policy.pdf",
        "Employees receive 18 paid leave days. Unused leave may be carried forward up to 5 days.",
    )
    assert (
        compute_evidence_attribution(
            "[S1] states employees receive 90 paid leave days and may carry forward 5 days.",
            [source],
        )["attribution_status"]
        == "unavailable"
    )
    assert (
        compute_evidence_attribution(
            "[S1] states employees do not receive 18 paid leave days and may carry forward 5 days.",
            [source],
        )["attribution_status"]
        == "unavailable"
    )


def test_partially_supported_multiple_citations_are_not_fully_attributed():
    sources = [
        _make_source(
            "S1", uuid4(), "leave.pdf", "Employees receive 18 paid leave days."
        ),
        _make_source("S2", uuid4(), "travel.pdf", "The hotel cap is 200 dollars."),
    ]
    result = compute_evidence_attribution(
        "Employees receive 18 paid leave days [S1] [S2].", sources
    )
    assert result["attribution_status"] == "partial"


def test_filtered_answer_keeps_supported_claims_and_drops_unsupported_claims():
    sources = [
        _make_source(
            "S1", uuid4(), "leave.pdf", "Employees receive 18 paid leave days."
        ),
        _make_source("S2", uuid4(), "apex.pdf", "Employees accrue 21 days annually."),
    ]
    result = supported_claim_answer(
        "Employees receive 18 paid leave days [S1]. "
        "Employees accrue 21 days annually [S2]. "
        "The office closes permanently on Friday.",
        sources,
    )
    assert result is not None
    content, attribution = result
    assert "18 paid leave days" in content and "21 days annually" in content
    assert "office closes" not in content
    assert attribution["attribution_status"] == "filtered"
    assert {doc["document_name"] for doc in attribution["document_sources"]} == {
        "leave.pdf",
        "apex.pdf",
    }
    assert (
        sum(doc["contribution_percentage"] for doc in attribution["document_sources"])
        == 100
    )


def test_broad_policy_listing_uses_only_ready_filename_candidates():
    from app.documents.model import Document

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    assert is_policy_listing_question("what are the policy availabele")
    assert is_policy_listing_question("Which policies are available?")
    assert not is_policy_listing_question("What security policies are available?")
    assert not is_policy_listing_question("What is the leave policy?")
    with Session(engine) as session, session.begin():
        for i, (name, status) in enumerate(
            [
                ("leave_policy.pdf", "ready"),
                ("security_policy.docx", "ready"),
                ("deleted_policy.pdf", "deleting"),
                ("pending_policy.pdf", "queued"),
                ("Project Atlas.docx", "ready"),
                ("Support SLA.txt", "ready"),
            ]
        ):
            session.add(
                Document(
                    name=name, format="pdf", sha256=f"{i:064x}", size=1, status=status
                )
            )
    answer = policy_filename_answer(engine)
    assert "leave\\_policy.pdf" in answer and "security\\_policy.docx" in answer
    assert "deleted_policy" not in answer and "pending_policy" not in answer
    assert "Project Atlas" not in answer and "Support SLA" not in answer
    assert "filename matches" in answer
    engine.dispose()


def test_policy_listing_streams_and_persists_without_fabricated_sources():
    import asyncio

    from app.documents.model import Document

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session, session.begin():
        session.add(
            Document(
                name="leave_policy.pdf",
                format="pdf",
                sha256="a" * 64,
                size=1,
                status="ready",
            )
        )
    app = FastAPI()
    app.include_router(router)
    app.state.engine = engine
    app.state.settings = SimpleNamespace(
        ai_chat_enabled=True, ollama_model="local", chat_history_max_messages=10
    )
    app.state.chat_locks = {}
    app.state.chat_generations = {}
    app.state.chat_semaphore = asyncio.Semaphore(1)
    app.state.ollama = object()
    with TestClient(app, base_url="http://127.0.0.1") as client:
        cid = client.post("/api/v1/chat/conversations", json={}).json()["id"]
        response = client.post(
            f"/api/v1/chat/conversations/{cid}/messages",
            json={"content": "what are the policy availabele"},
        )
        messages = client.get(f"/api/v1/chat/conversations/{cid}/messages").json()[
            "items"
        ]
    assert "event: completed" in response.text
    assert messages[-1]["attribution_status"] == "not_applicable"
    assert messages[-1]["sources"] == [] and messages[-1]["total_contribution"] is None
    assert "leave\\_policy.pdf" in messages[-1]["content"]
    engine.dispose()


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
