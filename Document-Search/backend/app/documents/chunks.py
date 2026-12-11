from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from functools import cache
from threading import Lock
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from docling_core.transforms.chunker import HybridChunker
    from docling_core.types.doc import DoclingDocument
    from sentence_transformers import SentenceTransformer
    from transformers import PreTrainedTokenizerBase

MODEL_ID = "BAAI/bge-base-en-v1.5"
MODEL_REVISION = "a5beb1e3e68b9ab74eb54cfd186867f64f240e1a"
EMBEDDING_DIMENSION = 768
TOKEN_LIMIT = 512
CHUNK_TOKENS = 384
CHUNK_OVERLAP = 48
TEXT_BLOCK_CHARS = 16_384


@dataclass(frozen=True)
class Chunk:
    text: str
    page_start: int | None = None
    page_end: int | None = None
    char_start: int | None = None
    char_end: int | None = None
    source_refs: tuple[str, ...] = ()


_model_lock = Lock()


@cache
def _load_embedding_model() -> SentenceTransformer:
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import LocalEntryNotFoundError
    from sentence_transformers import SentenceTransformer

    try:
        model_path = snapshot_download(
            MODEL_ID, revision=MODEL_REVISION, local_files_only=True
        )
    except LocalEntryNotFoundError:
        model_path = MODEL_ID
    return SentenceTransformer(
        model_path,
        revision=MODEL_REVISION if model_path == MODEL_ID else None,
        device="cpu",
        trust_remote_code=False,
        local_files_only=model_path != MODEL_ID,
    )


def embedding_model() -> SentenceTransformer:
    # functools.cache alone may run a cache miss concurrently in multiple threads.
    with _model_lock:
        return _load_embedding_model()


@cache
def document_chunker(tokens: int) -> HybridChunker:
    from docling_core.transforms.chunker import HybridChunker
    from docling_core.transforms.chunker.tokenizer.huggingface import (
        HuggingFaceTokenizer,
    )

    tokenizer = HuggingFaceTokenizer(
        tokenizer=embedding_model().tokenizer, max_tokens=tokens
    )
    return HybridChunker(tokenizer=tokenizer, merge_peers=True)


def text_chunks(
    text: str,
    tokenizer: PreTrainedTokenizerBase,
    *,
    size: int = CHUNK_TOKENS,
    overlap: int = CHUNK_OVERLAP,
) -> Iterator[Chunk]:
    base = 0
    while base < len(text):
        end = min(base + TEXT_BLOCK_CHARS, len(text))
        if end < len(text):
            boundary = max(
                text.rfind(" ", end - 256, end), text.rfind("\n", end - 256, end)
            )
            if boundary > base:
                end = boundary + 1
        block = text[base:end]
        offsets = tokenizer(
            block, add_special_tokens=False, return_offsets_mapping=True, verbose=False
        )["offset_mapping"]
        start = 0
        while start < len(offsets):
            stop = min(start + size, len(offsets))
            left, right = offsets[start][0], offsets[stop - 1][1]
            # A WordPiece fragment can tokenize differently as a standalone input.
            while (
                stop > start + 1
                and len(tokenizer.tokenize(block[left:right], verbose=False)) > size
            ):
                stop -= 1
                right = offsets[stop - 1][1]
            yield Chunk(
                text=block[left:right], char_start=base + left, char_end=base + right
            )
            if stop == len(offsets):
                break
            start = max(start + 1, stop - overlap)
        if end == len(text):
            break
        overlap_start = (
            offsets[-overlap][0] if overlap and len(offsets) > overlap else 0
        )
        base = base + overlap_start if overlap_start else end


def chunks_for(
    text: str, structured: DoclingDocument | None, *, size: int, overlap: int
) -> Iterator[Chunk]:
    tokenizer = embedding_model().tokenizer
    if structured is None:
        yield from text_chunks(text, tokenizer, size=size, overlap=overlap)
        return

    chunker = document_chunker(size - overlap)
    previous = None
    previous_headings = None
    for chunk in chunker.chunk(dl_doc=structured):
        content = chunker.contextualize(chunk=chunk).strip()
        if not content:
            continue
        items = chunk.meta.doc_items
        pages = [entry.page_no for item in items for entry in item.prov]
        current = Chunk(
            text=content,
            page_start=min(pages, default=None),
            page_end=max(pages, default=None),
            source_refs=tuple(item.self_ref for item in items),
        )
        if (
            overlap
            and previous is not None
            and previous_headings == chunk.meta.headings
            and (previous.page_start, previous.page_end)
            == (current.page_start, current.page_end)
        ):
            offsets = tokenizer(
                previous.text,
                add_special_tokens=False,
                return_offsets_mapping=True,
                verbose=False,
            )["offset_mapping"]
            if offsets:
                tail = previous.text[
                    offsets[max(0, len(offsets) - overlap)][0] :
                ].strip()
                content = f"{tail}\n\n{content}"
                current = replace(
                    current,
                    text=content,
                    source_refs=tuple(
                        dict.fromkeys(previous.source_refs + current.source_refs)
                    ),
                )
        # Docling can emit an oversized context for an unusually long heading.
        token_ids = tokenizer(
            current.text, add_special_tokens=False, truncation=False, verbose=False
        )["input_ids"]
        if len(token_ids) <= size:
            yield current
        else:
            for part in text_chunks(
                current.text, tokenizer, size=size, overlap=overlap
            ):
                yield replace(current, text=part.text)
        previous = Chunk(
            text=chunk.text,
            page_start=current.page_start,
            page_end=current.page_end,
            source_refs=tuple(item.self_ref for item in items),
        )
        previous_headings = chunk.meta.headings
