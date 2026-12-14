"""batches: the general notes column the planning box was always writing to (#403, T8).

``BatchPlanningPhase.vue`` has had a notes box since it was written. It saved
with ``emit('update-batch', { notes: batchNotes.value })``, the page sent that
to ``PUT /batches/{id}``, and ``BatchUpdate`` had no ``notes`` field -- so
pydantic dropped the key before the ``setattr`` loop ever saw it, the request
returned **200**, and the next page load showed an empty box. There was no
column for it to land in either. Someone typed a note about their brew,
pressed save, got no error, and lost it.

This adds the column. ``0070`` fills it from the 6 Brewfather notes that have
been stranded inside ``brewfather_data`` since the 2026-04-21 import.

Why a column and not ``conditioning_notes`` or ``batch_logs``
-------------------------------------------------------------
``conditioning_notes`` (``0066``) is the conditioning phase's own record, tied
to that phase's card; ``batch_logs`` is a timestamped stream of separate
entries. Neither is the thing the planning box is: one free-text field
belonging to the batch as a whole, editable from planning onwards. That is what
Brewfather stores as ``notes.batchNotes``, and the #368 design note (section
3.2) named this column as the follow-up rather than overloading either of the
other two.

TEXT and ``nullable=True``, no CHECK. There is nothing to constrain about free
text, and 28 of live's 34 batches have no note -- they must read as "no notes"
rather than as an empty one.

**On live this touches 0 rows**: one metadata-only ``ADD COLUMN ... NULL`` on
34 rows. ``0070`` is the revision that writes data; one job per revision, as
``0064``/``0065`` and ``0067``/``0068`` established.

Guarded off the inspector, so a re-run or a partially applied migration is a
no-op rather than an error.

Rollback: ``ADD COLUMN NULL``, so **this step alone rolls back by image** --
the column simply sits unread by an older build. ``0070`` writes rows, and the
two ship together in release 12, so see ``0070``'s note for what the release as
a whole rolls back by.

Revision ID: 0069_batch_notes_col
Revises: 0068_batch_taste_backfill
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0069_batch_notes_col"
down_revision = "0068_batch_taste_backfill"
branch_labels = None
depends_on = None

TABLE = "batches"

COLUMNS = (("notes", sa.Text()),)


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
    """Drop the column, returning ``batches`` to exactly its release-11 shape.

    Nothing else in the database refers to it, and ``0070`` never modified
    ``brewfather_data`` -- so once the column is gone, all 6 values ``0070``
    wrote are still sitting in the JSON blob they were copied from.

    It does mean a downgrade **discards any note typed into the planning box**
    after this release shipped. Dropping the column is the only way to undo
    adding it, so the cost is stated rather than designed away; ``0070``'s own
    downgrade is the step that exists for stopping one revision short without
    losing anything.
    """
    present = _existing_columns(op.get_bind())
    for name, _type in reversed(COLUMNS):
        if name not in present:
            continue
        op.drop_column(TABLE, name)
