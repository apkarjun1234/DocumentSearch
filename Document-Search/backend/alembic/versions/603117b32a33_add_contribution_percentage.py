"""add contribution percentage"""

import sqlalchemy as sa
from alembic import op

revision = "603117b32a33"
down_revision = "0013_perf_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {col["name"] for col in inspector.get_columns("chat_message_sources")}
    if "contribution_percentage" not in columns:
        op.add_column(
            "chat_message_sources",
            sa.Column("contribution_percentage", sa.Float(), nullable=True),
        )
    for table, index_name in (
        ("chat_message_sources", "ix_chat_message_sources_document_id"),
        ("chat_messages", "ix_chat_messages_parent_message_id"),
        ("documents", "ix_documents_format_status"),
        ("documents", "ix_documents_status_created_id"),
    ):
        existing = {idx["name"] for idx in inspector.get_indexes(table)}
        if index_name in existing:
            op.drop_index(index_name, table_name=table)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {col["name"] for col in inspector.get_columns("chat_message_sources")}
    if "contribution_percentage" in columns:
        op.drop_column("chat_message_sources", "contribution_percentage")
