"""Best-effort audit writes, isolated from the caller's transaction."""

import logging
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore

from sqlalchemy.orm import Session

from app.audit.model import AuditEvent

logger = logging.getLogger(__name__)
_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="audit")
_pending = BoundedSemaphore(1024)


def write_event(engine, **values):
    try:
        with Session(engine) as session, session.begin():
            session.add(AuditEvent(**values))
    except Exception:
        logger.exception("Unable to write audit event: %s", values.get("action"))


def record_event(engine, **values):
    # An in-memory SQLite StaticPool shares one connection across threads.
    # Avoid concurrent access to that connection in tests and local tooling.
    if engine.dialect.name == "sqlite" and engine.url.database in (
        None,
        "",
        ":memory:",
    ):
        write_event(engine, **values)
        return
    if not _pending.acquire(blocking=False):
        logger.error(
            "Audit queue is full; event was not recorded: %s", values.get("action")
        )
        return
    try:
        future = _executor.submit(write_event, engine, **values)
        future.add_done_callback(lambda _future: _pending.release())
    except Exception:
        _pending.release()
        logger.exception("Unable to schedule audit event: %s", values.get("action"))
