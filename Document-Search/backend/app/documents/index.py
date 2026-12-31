from collections.abc import Callable, Iterable
from itertools import batched

from opensearchpy import NotFoundError, OpenSearch

from app.documents.chunks import (
    EMBEDDING_DIMENSION,
    MODEL_ID,
    MODEL_REVISION,
    TOKEN_LIMIT,
    Chunk,
    embedding_model,
)
from app.documents.model import Document, ProcessingStage

BATCH_SIZE = 16

INDEX_BODY = {
    "settings": {"index.knn": True, "number_of_shards": 1, "number_of_replicas": 0},
    "mappings": {
        "dynamic": "strict",
        "_meta": {"embedding_model": MODEL_ID, "revision": MODEL_REVISION},
        "properties": {
            "document_id": {"type": "keyword"},
            "chunk_id": {"type": "keyword"},
            "title": {"type": "text"},
            "format": {"type": "keyword"},
            "ordinal": {"type": "integer"},
            "text": {"type": "text", "similarity": "BM25"},
            "page_start": {"type": "integer"},
            "page_end": {"type": "integer"},
            "char_start": {"type": "integer"},
            "char_end": {"type": "integer"},
            "source_refs": {"type": "keyword", "index": False},
            "embedding": {
                "type": "knn_vector",
                "dimension": EMBEDDING_DIMENSION,
                "method": {
                    "name": "hnsw",
                    "engine": "lucene",
                    "space_type": "cosinesimil",
                },
            },
        },
    },
}


class IndexingError(RuntimeError):
    pass


class DocumentIndex:
    def __init__(self, client: OpenSearch, name: str) -> None:
        self.client = client
        self.name = name

    def ensure_index(self) -> None:
        if not self.client.indices.exists(index=self.name):
            self.client.indices.create(index=self.name, body=INDEX_BODY)

    def remove(self, document_id: str) -> None:
        try:
            mappings = self.client.indices.get_mapping(index=self.name)
            mapping = mappings.get(self.name, {}).get("mappings", {})
            expected = INDEX_BODY["mappings"]
            properties = mapping.get("properties", {})
            method = properties.get("embedding", {}).get("method", {})
            if (
                mapping.get("_meta") != expected["_meta"]
                or mapping.get("dynamic") != expected["dynamic"]
                or any(
                    any(
                        properties.get(field, {}).get(key) != value
                        for key, value in definition.items()
                        if key != "method"
                    )
                    for field, definition in expected["properties"].items()
                )
                or any(
                    method.get(key) != value
                    for key, value in expected["properties"]["embedding"][
                        "method"
                    ].items()
                )
            ):
                raise IndexingError(
                    "The configured OpenSearch index mapping is incompatible."
                )
            # Make chunks from interrupted bulk writes visible to delete-by-query.
            self.refresh()
            reply = self.client.delete_by_query(
                index=self.name,
                body={"query": {"term": {"document_id": document_id}}},
                params={"refresh": "true"},
            )
        except NotFoundError:
            return
        if (
            reply.get("timed_out")
            or reply.get("failures")
            or reply.get("version_conflicts")
        ):
            raise IndexingError("OpenSearch did not remove every chunk.")

    def replace(
        self,
        document: Document,
        chunks: Iterable[Chunk],
        on_stage: Callable[[ProcessingStage], None] | None = None,
        on_progress: Callable[[int], None] | None = None,
    ) -> None:
        document_id = str(document.id)
        ordinal = 0
        batches = batched(chunks, BATCH_SIZE)
        while True:
            if on_stage is not None:
                on_stage("chunking")
            batch = next(batches, None)
            if batch is None:
                break
            if on_stage is not None:
                on_stage("embedding")
            model = embedding_model()
            texts = [chunk.text for chunk in batch]
            token_ids = model.tokenizer(
                texts, add_special_tokens=True, truncation=False, verbose=False
            )["input_ids"]
            if any(len(tokens) > TOKEN_LIMIT for tokens in token_ids):
                raise IndexingError("A chunk exceeds the embedding model token limit.")
            vectors = model.encode(
                texts,
                batch_size=BATCH_SIZE,
                normalize_embeddings=True,
                show_progress_bar=False,
                prompt="",
            ).tolist()
            if len(vectors) != len(batch):
                raise IndexingError("The embedding batch returned an unexpected size.")
            operations = []
            for chunk, embedding in zip(batch, vectors, strict=True):
                if len(embedding) != EMBEDDING_DIMENSION:
                    raise IndexingError(
                        "The embedding dimension does not match the index."
                    )
                chunk_id = f"{document_id}:{ordinal}"
                operations.extend(
                    (
                        {"index": {"_id": chunk_id}},
                        {
                            "document_id": document_id,
                            "chunk_id": chunk_id,
                            "title": document.name,
                            "format": document.format,
                            "ordinal": ordinal,
                            "text": chunk.text,
                            "page_start": chunk.page_start,
                            "page_end": chunk.page_end,
                            "char_start": chunk.char_start,
                            "char_end": chunk.char_end,
                            "source_refs": chunk.source_refs,
                            "embedding": embedding,
                        },
                    )
                )
                ordinal += 1
            if on_stage is not None:
                on_stage("indexing")
            if ordinal == len(batch):
                self.ensure_index()
                self.remove(document_id)
            reply = self.client.bulk(index=self.name, body=operations)
            results = [item.get("index", {}) for item in reply.get("items", [])]
            if (
                reply.get("errors")
                or len(results) != len(batch)
                or any(not 200 <= item.get("status", 0) < 300 for item in results)
            ):
                raise IndexingError("OpenSearch rejected one or more chunks.")
            if on_progress is not None:
                on_progress(ordinal)
        if not ordinal:
            raise IndexingError("No searchable chunks were produced.")
        if on_stage is not None:
            on_stage("indexing")
        self.refresh()

    def refresh(self) -> None:
        result = self.client.indices.refresh(index=self.name)
        if result.get("_shards", {}).get("failed", 0):
            raise IndexingError("OpenSearch did not refresh every shard.")
