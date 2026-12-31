from argparse import ArgumentParser
from uuid import UUID

from sqlalchemy import Engine, update
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import make_engine
from app.documents.model import Document


def queue_reindex(engine: Engine, document_ids: list[UUID] | None = None) -> int:
    query = update(Document).where(Document.status == "ready")
    if document_ids is not None:
        query = query.where(Document.id.in_(document_ids))
    with Session(engine) as session, session.begin():
        result = session.execute(
            query.values(status="queued", processing_stage=None, error=None,
                         indexed_chunks=None, total_chunks=None)
        )
        return result.rowcount


def main() -> None:
    parser = ArgumentParser(
        description="Queue existing Ready documents for reindexing."
    )
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--all", action="store_true", help="Queue all Ready documents.")
    scope.add_argument(
        "--document", type=UUID, action="append", help="Queue a Ready document by UUID."
    )
    args = parser.parse_args()
    engine = make_engine(Settings().database_url)
    try:
        count = queue_reindex(engine, args.document)
    finally:
        engine.dispose()
    print(f"Queued {count} document(s) for reindexing.")


if __name__ == "__main__":
    main()
