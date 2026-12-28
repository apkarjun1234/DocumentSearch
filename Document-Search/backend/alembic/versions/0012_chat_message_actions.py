"""Add chat request idempotency and source display metadata."""

import sqlalchemy as sa

from alembic import op

revision = "0012_chat_actions"
down_revision = "0011_history_groups"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chat_messages", sa.Column("request_id", sa.Uuid(), nullable=True))
    op.add_column(
        "chat_messages",
        sa.Column("parent_message_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_chat_messages_parent",
        "chat_messages",
        "chat_messages",
        ["parent_message_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_unique_constraint(
        "uq_chat_message_request", "chat_messages", ["conversation_id", "request_id"]
    )
    op.add_column(
        "chat_message_sources",
        sa.Column("document_format", sa.String(8), nullable=True),
    )
    op.add_column(
        "chat_message_sources", sa.Column("section_name", sa.String(500), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("chat_message_sources", "section_name")
    op.drop_column("chat_message_sources", "document_format")
    op.drop_constraint("uq_chat_message_request", "chat_messages", type_="unique")
    op.drop_constraint("fk_chat_messages_parent", "chat_messages", type_="foreignkey")
    op.drop_column("chat_messages", "parent_message_id")
    op.drop_column("chat_messages", "request_id")
