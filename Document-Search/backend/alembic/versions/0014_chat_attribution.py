"""Persist message-level attribution fields on chat_messages."""

import sqlalchemy as sa
from alembic import op

revision = "0014_chat_attribution"
down_revision = "603117b32a33"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {col["name"] for col in inspector.get_columns("chat_messages")}
    if "total_contribution" not in columns:
        op.add_column(
            "chat_messages",
            sa.Column("total_contribution", sa.Float(), nullable=True),
        )
    if "attribution_status" not in columns:
        op.add_column(
            "chat_messages",
            sa.Column("attribution_status", sa.String(length=24), nullable=True),
        )
    # The preceding migration dropped these indexes, including on databases
    # where it has already run. Restore them without assuming a fresh install.
    for table, name, columns in (
        ("chat_message_sources", "ix_chat_message_sources_document_id", ["document_id"]),
        ("chat_messages", "ix_chat_messages_parent_message_id", ["parent_message_id"]),
        ("documents", "ix_documents_format_status", ["format", "status"]),
        ("documents", "ix_documents_status_created_id", ["status", "created_at", "id"]),
    ):
        if name not in {index["name"] for index in inspector.get_indexes(table)}:
            op.create_index(name, table, columns)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {col["name"] for col in inspector.get_columns("chat_messages")}
    if "attribution_status" in columns:
        op.drop_column("chat_messages", "attribution_status")
    if "total_contribution" in columns:
        op.drop_column("chat_messages", "total_contribution")
