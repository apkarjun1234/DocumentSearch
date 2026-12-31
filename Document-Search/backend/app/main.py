import asyncio
import logging
from asyncio import to_thread
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from threading import Event, Thread
from typing import Literal

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from opensearchpy import OpenSearch, OpenSearchException
from pydantic import BaseModel
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.audit.routes import router as audit_router
from app.chat.provider import OllamaProvider
from app.chat.routes import recover_interrupted_generations
from app.chat.routes import router as chat_router
from app.config import Settings
from app.dashboard.routes import router as dashboard_router
from app.db import make_engine
from app.documents.chunks import embedding_model
from app.documents.index import DocumentIndex
from app.documents.processing import clean_storage_on_startup, run_worker
from app.documents.routes import router as documents_router
from app.search.history import router as history_router
from app.search.rerank import reranker
from app.search.routes import router as search_router

logger = logging.getLogger(__name__)


class Liveness(BaseModel):
    status: Literal["ok"] = "ok"


class Readiness(BaseModel):
    status: Literal["ready", "unavailable"]
    postgres: bool
    opensearch: bool
    embedding_model: Literal["loading", "ready", "failed"] = "loading"
    rerank_model: Literal["disabled", "loading", "ready", "failed"] = "disabled"


def postgres_ready(engine: Engine) -> bool:
    try:
        with engine.connect() as connection:
            return connection.scalar(text("SELECT 1")) == 1
    except SQLAlchemyError:
        logger.warning("PostgreSQL readiness check failed")
        return False


def opensearch_ready(client: OpenSearch) -> bool:
    try:
        return client.cluster.health().get("status") in {"green", "yellow"}
    except OpenSearchException:
        logger.warning("OpenSearch readiness check failed")
        return False


def initialize_embedding_model(application: FastAPI) -> None:
    try:
        embedding_model()
        application.state.embedding_status = "ready"
    except Exception:
        logger.exception("Embedding model initialization failed")
        application.state.embedding_status = "failed"


def initialize_reranker(application: FastAPI) -> None:
    try:
        reranker()
        application.state.rerank_status = "ready"
    except Exception:
        logger.exception("Reranker initialization failed")
        application.state.rerank_status = "failed"


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    engine = make_engine(settings.database_url)
    search = OpenSearch(str(settings.opensearch_url), timeout=3, max_retries=0)
    indexing_client = OpenSearch(
        str(settings.opensearch_url), timeout=30, max_retries=0
    )
    document_index = DocumentIndex(indexing_client, settings.opensearch_documents_index)
    application.state.engine = engine
    application.state.search_client = search
    application.state.settings = settings
    application.state.chat_locks = {}
    application.state.chat_generations = {}
    application.state.chat_semaphore = asyncio.Semaphore(
        settings.ai_max_concurrent_generations
    )
    application.state.ollama = OllamaProvider(
        str(settings.ollama_base_url),
        settings.ollama_model,
        settings.ollama_timeout_seconds,
        settings.ollama_keep_alive,
        settings.ai_temperature,
        settings.ai_context_window,
        settings.ai_max_output_tokens,
    )
    application.state.postgres_check = lambda: postgres_ready(engine)
    application.state.opensearch_check = lambda: opensearch_ready(search)
    application.state.embedding_status = "loading"
    application.state.rerank_status = (
        "loading" if settings.search_rerank_enabled else "disabled"
    )
    Thread(target=initialize_embedding_model, args=(application,), daemon=True).start()
    if settings.search_rerank_enabled:
        Thread(target=initialize_reranker, args=(application,), daemon=True).start()
    await to_thread(clean_storage_on_startup, engine, settings.storage_dir)
    await to_thread(recover_interrupted_generations, engine)
    stop = Event()
    worker = Thread(target=run_worker, args=(engine, settings, document_index, stop))
    worker.start()
    try:
        yield
    finally:
        stop.set()
        await to_thread(worker.join)
        await application.state.ollama.close()
        indexing_client.close()
        search.close()
        engine.dispose()


app = FastAPI(title="Intelligent Document Search", lifespan=lifespan)
app.include_router(documents_router)
app.include_router(dashboard_router)
app.include_router(search_router)
app.include_router(history_router)
app.include_router(chat_router)
app.include_router(audit_router)


@app.exception_handler(SQLAlchemyError)
async def database_error(_request: Request, _exc: SQLAlchemyError) -> JSONResponse:
    logger.warning("Document database operation failed")
    return JSONResponse(
        status_code=503,
        content={
            "detail": {
                "code": "database_unavailable",
                "message": "Document database is unavailable.",
            }
        },
    )


@app.get("/api/v1/health/live")
def live() -> Liveness:
    return Liveness()


@app.get("/api/v1/health", responses={503: {"model": Readiness}})
def health(request: Request, response: Response) -> Readiness:
    postgres_check: Callable[[], bool] = request.app.state.postgres_check
    opensearch_check: Callable[[], bool] = request.app.state.opensearch_check
    postgres = postgres_check()
    opensearch = opensearch_check()
    model_status = getattr(request.app.state, "embedding_status", "loading")
    rerank_status = getattr(request.app.state, "rerank_status", "disabled")
    if postgres and opensearch:
        return Readiness(
            status="ready",
            postgres=True,
            opensearch=True,
            embedding_model=model_status,
            rerank_model=rerank_status,
        )
    response.status_code = 503
    return Readiness(
        status="unavailable",
        postgres=postgres,
        opensearch=opensearch,
        embedding_model=model_status,
        rerank_model=rerank_status,
    )
