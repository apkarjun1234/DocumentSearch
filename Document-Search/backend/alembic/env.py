from alembic import context
from app.audit.model import AuditEvent  # noqa: F401
from app.chat.model import ChatConversation, ChatMessage, ChatMessageSource  # noqa: F401
from app.config import Settings
from app.db import make_engine
from app.documents.model import Document
from app.search.history import SearchHistory  # noqa: F401

database_url = Settings().database_url
target_metadata = Document.metadata

if context.is_offline_mode():
    context.configure(
        url=database_url, target_metadata=target_metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = make_engine(database_url)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=target_metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
