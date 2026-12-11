"""Create application-level search history."""

import sqlalchemy as sa

from alembic import op

revision = "0008_search_history"
down_revision = "0007_widen_document_format"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "search_history",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("query", sa.String(1000), nullable=False),
        sa.Column("mode", sa.String(8), nullable=False),
        sa.Column("result_count", sa.Integer(), nullable=False),
        sa.Column("took_ms", sa.Float(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "mode IN ('keyword', 'semantic', 'hybrid')", name="ck_history_mode"
        ),
        sa.CheckConstraint(
            "result_count >= 0 AND took_ms >= 0", name="ck_history_metrics"
        ),
    )
    op.create_index(
        "ix_search_history_created_id", "search_history", ["created_at", "id"]
    )
    op.create_index(
        "ix_search_history_mode_created", "search_history", ["mode", "created_at"]
    )


def downgrade() -> None:
    op.drop_table("search_history")
