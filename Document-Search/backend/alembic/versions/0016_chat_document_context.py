"""Persist conversation selections and message retrieval scopes."""

import sqlalchemy as sa

from alembic import op

revision = "0016_chat_document_context"
down_revision = "0015_audit_activity"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "chat_conversation_documents",
        sa.Column(
            "conversation_id",
            sa.Uuid(),
            sa.ForeignKey("chat_conversations.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("document_id", sa.Uuid(), primary_key=True),
        sa.Column("document_name", sa.String(255), nullable=False),
    )
    op.create_table(
        "chat_message_documents",
        sa.Column(
            "message_id",
            sa.Uuid(),
            sa.ForeignKey("chat_messages.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("document_id", sa.Uuid(), primary_key=True),
        sa.Column("document_name", sa.String(255), nullable=False),
    )


def downgrade():
    op.drop_table("chat_message_documents")
    op.drop_table("chat_conversation_documents")
