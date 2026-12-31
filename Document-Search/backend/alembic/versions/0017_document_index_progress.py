"""Track per-document chunk indexing progress."""

import sqlalchemy as sa

from alembic import op

revision = "0017_document_index_progress"
down_revision = "0016_chat_document_context"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("documents", sa.Column("indexed_chunks", sa.Integer(), nullable=True))
    op.add_column("documents", sa.Column("total_chunks", sa.Integer(), nullable=True))


def downgrade():
    op.drop_column("documents", "total_chunks")
    op.drop_column("documents", "indexed_chunks")
