"""Queue existing preview-ready documents for their first indexing pass."""

import sqlalchemy as sa

from alembic import op

revision = "0003_requeue_for_indexing"
down_revision = "0002_documents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("UPDATE documents SET status = 'queued' WHERE status = 'ready'"))


def downgrade() -> None:
    # Queue state is durable work and must survive a version rollback.
    pass
