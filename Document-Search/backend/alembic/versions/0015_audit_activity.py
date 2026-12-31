"""Add append-only audit activity snapshots."""

import sqlalchemy as sa

from alembic import op

revision = "0015_audit_activity"
down_revision = "0014_chat_attribution"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("description", sa.String(300), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.Column("document_name", sa.String(512), nullable=True),
        sa.Column("search_query", sa.Text(), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for name, columns in (
        ("ix_audit_created_id", ["created_at", "id"]),
        ("ix_audit_category_created", ["category", "created_at"]),
        ("ix_audit_action_created", ["action", "created_at"]),
        ("ix_audit_status_created", ["status", "created_at"]),
    ):
        op.create_index(name, "audit_events", columns)


def downgrade():
    op.drop_table("audit_events")
