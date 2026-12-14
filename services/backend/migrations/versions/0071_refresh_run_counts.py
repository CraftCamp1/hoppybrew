"""beer_style_refresh_runs: what the run changed, not just what it added (#438).

The run row has had ``imported_count`` and ``total_count`` since #46. Both are
about rows appearing, and from #438 on the refresh is mostly not about that:
it rewrites the text and the source link of styles that already exist. A run
that filled in 142 empty Brewers Association descriptions would have reported
"0 imported" and looked exactly like a run that did nothing -- which is what
live's two runs from 2026-07-08 say.

So two more counters, the ones the upsert already produces:

- ``updated_count``: rows that existed and had at least one column change.
- ``unchanged_count``: rows that matched and were already right. On a second
  run in a row this is the whole set, which is the signal that the refresh is
  idempotent.

Both ``nullable=True`` with no default: the two historical runs genuinely do
not know what they updated, and reading them as 0 would be a claim the data
does not support. The app shows a missing count as nothing, never as 0.

**On live this touches 0 rows**: two metadata-only ``ADD COLUMN ... NULL`` on
a 2-row table.

Guarded off the inspector, so a re-run or a partially applied migration is a
no-op rather than an error.

Rollback: ``ADD COLUMN NULL`` only, so **this rolls back by image alone** --
an older build simply does not read the two columns. Nothing else in the
database refers to them and no other revision ships with it.

Revision ID: 0071_refresh_run_counts
Revises: 0070_batch_notes_backfill
Create Date: 2026-10-25
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0071_refresh_run_counts"
down_revision = "0070_batch_notes_backfill"
branch_labels = None
depends_on = None

TABLE = "beer_style_refresh_runs"

COLUMNS = (
    ("updated_count", sa.Integer()),
    ("unchanged_count", sa.Integer()),
)


def _existing_columns(bind) -> set:
    inspector = sa.inspect(bind)
    if not inspector.has_table(TABLE):
        return set()
    return {col["name"] for col in inspector.get_columns(TABLE)}


def upgrade() -> None:
    present = _existing_columns(op.get_bind())
    for name, type_ in COLUMNS:
        if name in present:
            continue
        op.add_column(TABLE, sa.Column(name, type_, nullable=True))


def downgrade() -> None:
    """Drop both columns, returning the table to its release-12 shape.

    This discards the per-run update counts recorded since the release. The
    runs themselves, their status and their totals are untouched, and the
    styles the runs wrote are not affected at all -- the counters are a record
    of what happened, not the thing that happened.
    """
    present = _existing_columns(op.get_bind())
    for name, _type in reversed(COLUMNS):
        if name not in present:
            continue
        op.drop_column(TABLE, name)
