"""batches: fill ``notes`` from brewfather_data.notes.batchNotes (#403, T8).

``0069`` added the column; this copies into it the batch notes the brewer wrote in
Brewfather, which have been inside ``brewfather_data`` since the 2026-04-21
import with no screen in HoppyBrew displaying them and no column to hold them.

A data migration rather than a read-time mapping, for the three reasons
``0068`` gives: the value means exactly what the column means (``batchNotes``
*is* the batch's notes), a read-time mapping would make every consumer carry an
``if JSON else column`` branch forever, and it is safely reversible because
**``brewfather_data`` is not modified** -- the raw record survives untouched.

Counts, measured on a read-only ``pg_dump`` of ``hoppybrew-db`` taken
2026-10-21 17:33 CEST and restored into a throwaway PostgreSQL. These reproduce
the number GitHub #403 measured.

**6 rows** are UPDATEd, one column each:

=====================  ==========================================  =====
target column          source                                      rows
=====================  ==========================================  =====
``notes``              ``notes.batchNotes``, a non-empty string        6
=====================  ==========================================  =====

The ids are 4, 7, 11, 12, 16 and 23. The notes are brew-day corrections worth
keeping -- a measured mash pH, a forgotten Irish moss, a volume compensation,
and on id 23 a long "lessons learned from the first brew batch".

Every write is conditional on the column still being NULL, so a re-run is a
no-op and a partially applied migration completes rather than overwrites.

The ``batchNotes`` census, by JSON type
---------------------------------------
Of live's 34 batches: 33 carry ``brewfather_data``, and under ``notes`` the
``batchNotes`` key is **JSON ``null`` on 26**, a **string on 7**, and absent on
1 (the batch that has no ``brewfather_data`` at all). So the SQL test for
presence counts 32, and only the *value* test gives the right answer -- the
same trap ``0068``'s ``tasteRating`` census had, and the reason ``_as_notes``
checks the type and the stripped length rather than the key.

One string is empty after stripping: 1 row, id 1
------------------------------------------------
It is left NULL, on ``0068._as_notes``'s reasoning. A note stored as ``''``
renders as a notes record that says nothing, which reads worse than "no notes"
because it looks like someone deliberately wrote nothing. NULL is the one
representation of "no note" and this keeps it the only one. The row is id 1 on
live, and the count is measured per row rather than asserted about an id, so
the log line says something true on any database.

Why this downgrade is exact
---------------------------
It clears ``notes`` only where the stored value still **equals** what
``_desired_values`` would compute from that row's own ``brewfather_data``. A
note the brewer has since edited in the planning box, or one typed onto a batch
that was never imported, is left alone -- a downgrade must not destroy data
newer than itself.

Because ``brewfather_data`` is never touched, a full
``downgrade 0068_batch_taste_backfill`` restores the database to exactly its
release-11 state: ``0069`` drops the column, and every value this revision
wrote is still in the JSON blob it was copied from. Release 12 can therefore
roll back by **downgrade plus image**, with the one caveat that a note typed
into the planning box after the deploy is lost with the column. The pre-deploy
dump is what makes that caveat recoverable.

Revision ID: 0070_batch_notes_backfill
Revises: 0069_batch_notes_col
Create Date: 2026-10-21
"""

import json
import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0070_batch_notes_backfill"
down_revision = "0069_batch_notes_col"
branch_labels = None
depends_on = None

logger = logging.getLogger("alembic.runtime.migration")

TABLE = "batches"

# Every column this revision can write. The downgrade walks the same list.
BACKFILLED_COLUMNS = ("notes",)


def _as_dict(value):
    """``brewfather_data`` as a dict, whatever the driver handed back.

    psycopg deserialises ``json``/``jsonb`` for us; a text-typed column or
    another driver would not.
    """
    if isinstance(value, dict):
        return value
    if isinstance(value, (str, bytes)):
        try:
            parsed = json.loads(value)
        except (ValueError, TypeError):
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _as_notes(value):
    """A note worth storing, or ``None``.

    Only a JSON string counts, and only one with something in it after
    stripping. 26 live rows hold JSON ``null`` here and one holds a string that
    is empty once stripped (id 1) -- and an empty note stored as ``''`` would
    render as a notes record that says nothing, which is worse than "no notes".
    """
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def _desired_values(blob) -> dict:
    """What the backfill would write for one row, by column name.

    The single source of truth for both directions: ``upgrade`` writes these
    into NULL columns, and ``downgrade`` clears a column only where the stored
    value still equals what this returns. Keys are omitted entirely when there
    is no source value, so "no source" and "a source whose value is None" never
    get confused.
    """
    data = _as_dict(blob)
    notes = data.get("notes") or {}

    values = {}

    batch_notes = _as_notes(notes.get("batchNotes"))
    if batch_notes is not None:
        values["notes"] = batch_notes

    return values


def _is_refused_empty(blob) -> bool:
    """Did this row carry a ``batchNotes`` string that is empty once stripped?

    Measured per row rather than asserted about a hard-coded id, so the log
    line says something true on any database. On live this is one row, id 1.
    """
    notes = _as_dict(blob).get("notes") or {}
    value = notes.get("batchNotes")
    return isinstance(value, str) and not value.strip()


def _rows(bind):
    """Every batch that could have something to migrate."""
    columns = ", ".join(("id", "brewfather_data") + BACKFILLED_COLUMNS)
    return bind.execute(
        sa.text(
            "SELECT {columns} FROM {table} "  # nosec B608 # table and columns are module constants
            "WHERE brewfather_data IS NOT NULL ORDER BY id".format(
                columns=columns, table=TABLE
            )
        )
    ).mappings().all()


def _update(bind, batch_id: int, assignments: dict) -> None:
    sets = ", ".join("{c} = :{c}".format(c=column) for column in assignments)
    params = dict(assignments)
    params["row_id"] = batch_id
    bind.execute(
        sa.text(
            "UPDATE {table} SET {sets} WHERE id = :row_id".format(  # nosec B608 # column names are module constants; values are bound parameters
                table=TABLE, sets=sets
            )
        ),
        params,
    )


def upgrade() -> None:
    bind = op.get_bind()

    per_column = {column: 0 for column in BACKFILLED_COLUMNS}
    rows_touched = 0
    refused_empty = []

    for row in _rows(bind):
        desired = _desired_values(row["brewfather_data"])
        # Only where the column is still NULL: that is what makes a re-run a
        # no-op and what stops this from overwriting anything a brewer has
        # since typed into the planning box.
        assignments = {
            column: value
            for column, value in desired.items()
            if row[column] is None
        }

        if _is_refused_empty(row["brewfather_data"]) and row["notes"] is None:
            refused_empty.append(row["id"])

        if not assignments:
            continue
        _update(bind, row["id"], assignments)
        rows_touched += 1
        for column in assignments:
            per_column[column] += 1

    if refused_empty:
        logger.info(
            "0070: %s batch(es) carry a Brewfather batchNotes that is empty "
            "once stripped and are left with no note, because an empty note "
            "reads worse than none (ids: %s)",
            len(refused_empty),
            ", ".join(str(batch_id) for batch_id in refused_empty),
        )

    logger.info(
        "0070: filled notes on %s batches (%s)",
        rows_touched,
        ", ".join(
            "{c}={n}".format(c=column, n=count)
            for column, count in per_column.items()
            if count
        )
        or "nothing to fill",
    )


def downgrade() -> None:
    """Clear only the values this revision wrote, and only if still untouched.

    For every batch, ``notes`` is set back to NULL **if and only if** its
    stored value still equals what ``_desired_values`` would compute from that
    row's ``brewfather_data``. A note a brewer has since edited in the planning
    box -- or one on a batch that was never imported from Brewfather -- is left
    alone, because a downgrade must not destroy data newer than itself.

    It does **not** touch ``brewfather_data`` (the upgrade never read it for
    anything but a copy), ``conditioning_notes`` or ``batch_logs``. Nothing in
    this revision writes those.

    ``0069``'s downgrade drops the column one step later, so a full
    ``downgrade 0068_batch_taste_backfill`` removes the notes whether this step
    cleared them or not. This step exists so that stopping at ``0069`` is a
    defined state rather than "the column is there, full of values whose
    revision is no longer applied".
    """
    bind = op.get_bind()

    cleared_rows = 0
    for row in _rows(bind):
        desired = _desired_values(row["brewfather_data"])
        assignments = {
            column: None
            for column, value in desired.items()
            if row[column] is not None and row[column] == value
        }
        if not assignments:
            continue
        _update(bind, row["id"], assignments)
        cleared_rows += 1

    logger.info(
        "0070 downgrade: cleared backfilled notes on %s batches",
        cleared_rows,
    )
