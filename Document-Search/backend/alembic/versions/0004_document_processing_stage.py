"""Persist the current document-processing stage."""

import sqlalchemy as sa

from alembic import op

revision = "0004_document_processing_stage"
down_revision = "0003_requeue_for_indexing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("processing_stage", sa.String(16)))
    op.create_check_constraint(
        "ck_documents_processing_stage",
        "documents",
        "processing_stage IN ('extracting', 'chunking', 'embedding', 'indexing')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_documents_processing_stage", "documents", type_="check")
    op.drop_column("documents", "processing_stage")
