"""batches: the four conditioning columns (#368 T7c).

Conditioning is the phase that records nothing today:
``BatchConditioningPhase.vue`` is a sentence and a button, and the only durable
trace a conditioning batch leaves is the ``batch_workflow_history`` row that
put it there. These four columns give the phase something to remember.

The four, all ``nullable=True``:

- ``conditioning_start_date`` (DATE) -- the calendar event and "days in
  conditioning". Defaulted to today by the validated status transition when a
  batch enters conditioning with it empty, and editable afterwards.
- ``conditioning_temp_c`` (FLOAT) -- one number, named for its unit.
- ``planned_packaging_date`` (DATE) -- the "Package / Keg" calendar event for a
  batch that has not been packaged yet.
- ``conditioning_notes`` (TEXT).

What deliberately does **not** get a column: cold crash, dry hop and fining.
The first two are already ``batch_tasks`` rows with a ``milestone_type``, which
is the table that drives the calendar and the schedule editor, and duplicating
them here would be a second source of truth for a date the app already stores.
Fining goes in the notes -- one user, one fining agent, and no evidence in the
data that it is tracked (design note 2.1).

No CHECK constraints, unlike ``0064``: none of the four is a closed set, so
there is no set to constrain. That also means nothing here is
PostgreSQL-specific.

**On live this touches 0 rows.** 34 batches, four metadata-only
``ADD COLUMN ... NULL`` statements, and **no backfill** -- there is nothing
honest to backfill from. ``batch_workflow_history`` holds 3
``fermenting -> conditioning`` rows whose ``changed_at`` could be read as a
start date, but two of those three batches have since moved on and the third is
a 2021 Brewfather import that was bottled five years ago; writing a
conditioning start date onto them would invent a fact rather than recover one.

Guarded per column off the inspector, so a re-run or a partially applied
migration is a no-op.

Rollback: because nothing is backfilled, every value in these columns was typed
into the conditioning card after this release shipped. A downgrade therefore
loses only that, and needs no pre-deploy dump to be reversible -- unlike
``0065``, which wrote 33 rows.

Revision ID: 0066_batch_conditioning_cols
Revises: 0065_batch_packaging_backfill
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0066_batch_conditioning_cols"
down_revision = "0065_batch_packaging_backfill"
branch_labels = None
depends_on = None

TABLE = "batches"

COLUMNS = (
    ("conditioning_start_date", sa.Date()),
    ("conditioning_temp_c", sa.Float()),
    ("planned_packaging_date", sa.Date()),
    ("conditioning_notes", sa.Text()),
)


def _existing_columns(bind) -> set:
    inspector = sa.inspect(bind)
    if not inspector.has_table(TABLE):
        return set()
    return {col["name"] for col in inspector.get_columns(TABLE)}


def upgrade() -> None:
    bind = op.get_bind()

    present = _existing_columns(bind)
    for name, type_ in COLUMNS:
        if name in present:
            continue
        op.add_column(TABLE, sa.Column(name, type_, nullable=True))


def downgrade() -> None:
    """Drop the four columns, in reverse.

    This returns ``batches`` to exactly its release-9 shape. Nothing else in
    the database refers to these columns -- the ``keg_day`` milestone tasks the
    card keeps in step with ``planned_packaging_date`` are ordinary
    ``batch_tasks`` rows that predate this release and survive it.
    """
    bind = op.get_bind()

    present = _existing_columns(bind)
    for name, _type in reversed(COLUMNS):
        if name not in present:
            continue
        op.drop_column(TABLE, name)
