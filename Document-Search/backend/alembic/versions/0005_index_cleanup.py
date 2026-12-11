"""Persist cleanup jobs for documents whose indexing failed."""

import sqlalchemy as sa

from alembic import op

revision = "0005_index_cleanup"
down_revision = "0004_document_processing_stage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column(
            "index_cleanup_pending",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )
    op.execute(
        sa.text(
            "UPDATE documents SET index_cleanup_pending = true WHERE status = 'failed'"
        )
    )


def downgrade() -> None:
    op.drop_column("documents", "index_cleanup_pending")
