import re
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from app.documents.chunks import CHUNK_TOKENS, Chunk, chunks_for, text_chunks
from app.documents.index import INDEX_BODY, DocumentIndex, IndexingError
from app.documents.model import Document


def test_text_chunks_keep_offsets_and_overlap() -> None:
    text = "word " * (CHUNK_TOKENS + 20)

    def tokenizer(block: str, **_options):
        return {
            "offset_mapping": [match.span() for match in re.finditer(r"\S+", block)]
        }

    tokenizer.tokenize = lambda value, **_: value.split()
    first, second = list(text_chunks(text, tokenizer))
    assert first.text == text[first.char_start : first.char_end]
    assert second.text == text[second.char_start : second.char_end]
    assert len(first.text.split()) == CHUNK_TOKENS
    assert second.char_start < first.char_end


@pytest.mark.parametrize("overlap", [0, 12])
def test_text_chunking_honors_custom_limits(overlap: int) -> None:
    text = " ".join(f"word{i}" for i in range(200))

    def tokenizer(block: str, **_options):
        offsets = [match.span() for match in re.finditer(r"\S+", block)]
        return {"offset_mapping": offsets}

    tokenizer.tokenize = lambda value, **_: value.split()
    chunks = list(text_chunks(text, tokenizer, size=64, overlap=overlap))
    assert all(len(chunk.text.split()) <= 64 for chunk in chunks)
    for left, right in zip(chunks, chunks[1:], strict=False):
        if overlap:
            assert left.text.split()[-overlap:] == right.text.split()[:overlap]
        else:
            assert left.char_end < right.char_start


def test_structured_overlap_keeps_source_references(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def part(body: str, reference: str, heading: str):
        item = SimpleNamespace(self_ref=reference, prov=[SimpleNamespace(page_no=1)])
        meta = SimpleNamespace(doc_items=[item], headings=[heading])
        return SimpleNamespace(text=body, meta=meta)

    items = [
        part("first same section closing words", "#/texts/0", "Heading"),
        part("second same section begins", "#/texts/1", "Heading"),
        part("another section starts", "#/texts/2", "Different"),
    ]
    chunker = SimpleNamespace(
        chunk=lambda **_: items,
        contextualize=lambda chunk: f"{chunk.meta.headings[0]}\n{chunk.text}",
    )

    def tokenizer(text: str, **_options):
        offsets = [match.span() for match in re.finditer(r"\S+", text)]
        return {"offset_mapping": offsets, "input_ids": list(range(len(offsets)))}

    module = "app.documents.chunks."
    monkeypatch.setattr(module + "document_chunker", lambda _: chunker)
    monkeypatch.setattr(
        module + "embedding_model", lambda: SimpleNamespace(tokenizer=tokenizer)
    )
    first, second, third = chunks_for("", Mock(), size=64, overlap=2)
    assert first.text.startswith("Heading")
    assert second.text.startswith("closing words\n\nHeading")
    assert second.source_refs == ("#/texts/0", "#/texts/1")
    assert second.page_start == second.page_end == 1
    assert third.text.startswith("Different")
    assert third.source_refs == ("#/texts/2",)


def test_partial_bulk_error_is_reported_to_worker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = Mock()
    client.indices.exists.return_value = True
    client.indices.get_mapping.return_value = {"test-chunks": INDEX_BODY}
    client.indices.refresh.return_value = {"_shards": {"failed": 0}}
    client.delete_by_query.return_value = {"failures": [], "version_conflicts": 0}
    client.bulk.return_value = {
        "errors": True,
        "items": [{"index": {"status": 201}}, {"index": {"status": 429}}],
    }
    vectors = Mock()
    vectors.tolist.return_value = [[0.0] * 768, [0.0] * 768]
    model = SimpleNamespace(
        tokenizer=Mock(return_value={"input_ids": [[1], [1]]}),
        encode=Mock(return_value=vectors),
    )
    monkeypatch.setattr("app.documents.index.embedding_model", lambda: model)
    document = Document(id=uuid4(), name="example.txt", format="txt")
    index = DocumentIndex(client, "test-chunks")
    stages = []

    with pytest.raises(IndexingError, match="rejected"):
        index.replace(document, [Chunk("one"), Chunk("two")], stages.append)

    assert stages == ["chunking", "embedding", "indexing"]
    assert client.delete_by_query.call_count == 1
    query = {"query": {"term": {"document_id": str(document.id)}}}
    assert all(
        call.kwargs["body"] == query for call in client.delete_by_query.call_args_list
    )


def test_rejects_incompatible_index_before_deleting_chunks() -> None:
    client = Mock()
    client.indices.get_mapping.return_value = {"other-index": {"mappings": {}}}
    with pytest.raises(IndexingError, match="incompatible"):
        DocumentIndex(client, "other-index").remove(str(uuid4()))
    client.delete_by_query.assert_not_called()


def test_index_progress_counts_only_successful_bulk_batches(monkeypatch) -> None:
    client = Mock()
    client.indices.exists.return_value = True
    client.indices.get_mapping.return_value = {"test-chunks": INDEX_BODY}
    client.indices.refresh.return_value = {"_shards": {"failed": 0}}
    client.delete_by_query.return_value = {"failures": [], "version_conflicts": 0}
    client.bulk.side_effect = [
        {"errors": False, "items": [{"index": {"status": 201}}] * 16},
        {"errors": True, "items": [{"index": {"status": 429}}]},
    ]
    model = SimpleNamespace(
        tokenizer=lambda texts, **kwargs: {"input_ids": [[1] for _ in texts]},
        encode=lambda texts, **kwargs: SimpleNamespace(
            tolist=lambda: [[0.0] * 768 for _ in texts]
        ),
    )
    monkeypatch.setattr("app.documents.index.embedding_model", lambda: model)
    progress = []
    with pytest.raises(IndexingError):
        DocumentIndex(client, "test-chunks").replace(
            Document(id=uuid4(), name="example.txt", format="txt"),
            [Chunk(str(i)) for i in range(17)], on_progress=progress.append,
        )
    assert progress == [16]
