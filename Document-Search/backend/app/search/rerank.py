from functools import cache
from threading import Lock

MODEL_ID = "cross-encoder/ms-marco-MiniLM-L6-v2"
MODEL_REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"
_lock = Lock()


@cache
def _load_model():
    from sentence_transformers import CrossEncoder

    try:
        return CrossEncoder(
            MODEL_ID, revision=MODEL_REVISION, device="cpu",
            local_files_only=True, trust_remote_code=False,
        )
    except OSError:
        return CrossEncoder(
            MODEL_ID, revision=MODEL_REVISION, device="cpu", trust_remote_code=False,
        )


def reranker():
    with _lock:
        return _load_model()


def rerank(query: str, hits: list[dict], limit: int) -> list[dict]:
    selected = hits[:limit]
    if not selected:
        return hits
    scores = reranker().predict(
        [(query, hit["_source"]["text"]) for hit in selected],
        show_progress_bar=False,
    )
    ranked = sorted(zip(scores, selected, strict=True), key=lambda item: -item[0])
    return [hit for _, hit in ranked] + hits[limit:]
