"""Persist filters and prepare atomic deduplication for search history."""

import hashlib

import sqlalchemy as sa

from alembic import op

revision = "0010_history_dedupe"
down_revision = "0009_ai_chat"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("search_history", sa.Column("formats", sa.JSON(), nullable=True))
    op.add_column(
        "search_history",
        sa.Column("filter_metadata_known", sa.Boolean(), nullable=True),
    )
    op.add_column("search_history", sa.Column("from_date", sa.Date(), nullable=True))
    op.add_column("search_history", sa.Column("to_date", sa.Date(), nullable=True))
    op.add_column(
        "search_history", sa.Column("identity_key", sa.String(64), nullable=True)
    )
    op.add_column(
        "search_history", sa.Column("dedupe_key", sa.String(64), nullable=True)
    )

    connection = op.get_bind()
    table = sa.table(
        "search_history",
        sa.column("id", sa.Uuid()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("formats", sa.JSON()),
        sa.column("filter_metadata_known", sa.Boolean()),
        sa.column("from_date", sa.Date()),
        sa.column("to_date", sa.Date()),
        sa.column("identity_key", sa.String(64)),
        sa.column("dedupe_key", sa.String(64)),
    )
    rows = connection.execute(
        sa.select(table.c.id).order_by(table.c.created_at.asc(), table.c.id.asc())
    )
    for (history_id,) in rows:
        # The old table did not persist filters. Keep each row independent rather
        # than merging searches whose mode/query match but whose filters are unknown.
        legacy_key = hashlib.sha256(f"legacy:{history_id}".encode("utf-8")).hexdigest()
        connection.execute(
            sa.update(table)
            .where(table.c.id == history_id)
            .values(
                formats=[],
                filter_metadata_known=False,
                from_date=None,
                to_date=None,
                identity_key=legacy_key,
                dedupe_key=legacy_key,
            )
        )

    op.alter_column("search_history", "formats", nullable=False)
    op.alter_column("search_history", "filter_metadata_known", nullable=False)
    op.alter_column("search_history", "identity_key", nullable=False)
    op.alter_column("search_history", "dedupe_key", nullable=False)
    op.create_index(
        "ix_search_history_identity_created",
        "search_history",
        ["identity_key", "created_at"],
    )
    op.create_index(
        "uq_search_history_dedupe_key",
        "search_history",
        ["dedupe_key"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_search_history_dedupe_key", table_name="search_history")
    op.drop_index("ix_search_history_identity_created", table_name="search_history")
    op.drop_column("search_history", "dedupe_key")
    op.drop_column("search_history", "identity_key")
    op.drop_column("search_history", "to_date")
    op.drop_column("search_history", "from_date")
    op.drop_column("search_history", "filter_metadata_known")
    op.drop_column("search_history", "formats")
