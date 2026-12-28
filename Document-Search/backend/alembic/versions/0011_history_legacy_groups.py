"""Group legacy history by known query/mode fields without removing rows."""

import hashlib
import json
import unicodedata

import sqlalchemy as sa

from alembic import op

revision = "0011_history_groups"
down_revision = "0010_history_dedupe"
branch_labels = None
depends_on = None


def _legacy_group_key(query: str, mode: str) -> str:
    normalized = " ".join(unicodedata.normalize("NFKC", query).casefold().split())
    value = json.dumps(
        [normalized, mode, [], None, None],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def upgrade() -> None:
    connection = op.get_bind()
    table = sa.table(
        "search_history",
        sa.column("id", sa.Uuid()),
        sa.column("query", sa.String(1000)),
        sa.column("mode", sa.String(8)),
        sa.column("filter_metadata_known", sa.Boolean()),
        sa.column("identity_key", sa.String(64)),
    )
    rows = connection.execute(
        sa.select(table.c.id, table.c.query, table.c.mode).where(
            table.c.filter_metadata_known.is_(False)
        )
    )
    for history_id, query, mode in rows:
        connection.execute(
            sa.update(table)
            .where(table.c.id == history_id)
            .values(identity_key=_legacy_group_key(query, mode))
        )


def downgrade() -> None:
    connection = op.get_bind()
    table = sa.table(
        "search_history",
        sa.column("id", sa.Uuid()),
        sa.column("filter_metadata_known", sa.Boolean()),
        sa.column("identity_key", sa.String(64)),
    )
    rows = connection.execute(
        sa.select(table.c.id).where(table.c.filter_metadata_known.is_(False))
    )
    for (history_id,) in rows:
        identity_key = hashlib.sha256(
            f"legacy:{history_id}".encode("utf-8")
        ).hexdigest()
        connection.execute(
            sa.update(table)
            .where(table.c.id == history_id)
            .values(identity_key=identity_key)
        )
