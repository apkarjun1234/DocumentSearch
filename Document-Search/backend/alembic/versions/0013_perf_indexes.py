"""Add contribution_percentage to chat_message_sources"""
from alembic import op
import sqlalchemy as sa


revision = '0013_perf_indexes'
down_revision = '0012_chat_actions'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "chat_message_sources",
        sa.Column("contribution_percentage", sa.Float(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("chat_message_sources", "contribution_percentage")
