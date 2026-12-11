"""Widen document format for additional supported types."""

import sqlalchemy as sa

from alembic import op

revision = "0007_widen_document_format"
down_revision = "0006_document_relative_path"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "documents",
        "format",
        existing_type=sa.String(length=4),
        type_=sa.String(length=8),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "documents",
        "format",
        existing_type=sa.String(length=8),
        type_=sa.String(length=4),
        existing_nullable=False,
    )
