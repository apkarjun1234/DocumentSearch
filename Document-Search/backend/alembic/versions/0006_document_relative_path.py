"""Store browser-selected folder paths as document metadata."""

import sqlalchemy as sa

from alembic import op

revision = "0006_document_relative_path"
down_revision = "0005_index_cleanup"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("relative_path", sa.String(2048)))


def downgrade() -> None:
    op.drop_column("documents", "relative_path")
