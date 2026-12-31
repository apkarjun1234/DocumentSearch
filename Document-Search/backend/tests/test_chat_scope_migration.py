import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text


def test_scope_migration_preserves_existing_conversations(monkeypatch):
    path = Path(__file__).parents[1] / "alembic/versions/0016_chat_document_context.py"
    spec = importlib.util.spec_from_file_location("scope_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(
            text("CREATE TABLE chat_conversations (id CHAR(32) PRIMARY KEY)")
        )
        connection.execute(text("CREATE TABLE chat_messages (id CHAR(32) PRIMARY KEY)"))
        connection.execute(text("INSERT INTO chat_conversations VALUES ('existing')"))
        monkeypatch.setattr(
            migration, "op", Operations(MigrationContext.configure(connection))
        )
        migration.upgrade()
        assert {"chat_conversation_documents", "chat_message_documents"}.issubset(
            inspect(connection).get_table_names()
        )
        assert connection.scalar(text("SELECT count(*) FROM chat_conversations")) == 1
        migration.downgrade()
        assert connection.scalar(text("SELECT count(*) FROM chat_conversations")) == 1
