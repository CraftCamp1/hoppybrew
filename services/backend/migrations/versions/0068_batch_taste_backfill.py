"""batches: fill the taste columns from brewfather_data (#368 T7d).

``0067`` added the columns; this copies into them the tasting
record the brewer wrote in Brewfather, which has been inside ``brewfather_data``
since the 2026-04-21 import with no screen in HoppyBrew displaying it.

A data migration rather than a read-time mapping, for 3.4's three reasons: the
values mean exactly what the columns mean (``tasteNotes`` *is* the tasting
note), a read-time mapping would make every consumer carry an
``if JSON else column`` branch forever, and it is safely reversible because
**``brewfather_data`` is not modified** -- the raw record survives untouched.

Counts, measured on a read-only ``pg_dump`` of ``hoppybrew-db`` taken
2026-10-21 14:32 CEST and restored into a throwaway PostgreSQL. These reproduce
the design note's table exactly.

**10 distinct rows** are UPDATEd, **18 field writes**:

=====================  ==========================================  =====
target column          source                                      rows
=====================  ==========================================  =====
``taste_notes``        ``notes.tasteNotes``, a non-empty string       10
``taste_rating``       ``notes.tasteRating``, a number ``> 0``         8
=====================  ==========================================  =====

The 8 rating rows are a **strict subset** of the 10 notes rows: ids 2, 6, 15,
16, 17, 23, 24, 25 get both, ids 13 and 22 get a note and no rating. Ratings
written: 100 (x5), 81, 21, 3.

Every write is conditional on the column still being NULL, so a re-run is a
no-op and a partially applied migration completes rather than overwrites.

The ``tasteRating`` census has a trap in it
-------------------------------------------
The *key* ``tasteRating`` is present on all 33 batches that carry
``brewfather_data``, so ``brewfather_data->'notes'->'tasteRating' IS NOT NULL``
counts 33 in SQL. But on 24 of those rows the value is JSON ``null``. **Nine
rows carry an actual number**, of which eight are greater than zero -- which is
what design note 1.3 says, and the reason this module tests the *value* rather
than the presence of the key. ``_as_rating`` returns ``None`` for JSON null,
for a string, and for a bool, so none of the 24 produces a write.

``tasteRating = 0`` is left NULL: 1 row, id 33
----------------------------------------------
Per 3.4, and per the CHECK ``0067`` added. On a 0-100 scale a stored 0 cannot
be told apart from "never rated", and the house rule is that a missing value is
never shown as 0 -- so NULL is the one representation of unrated, and writing a
0 would create a second one. The row is id 33 on live.

Skipping a value out of someone's own record deserves to be visible rather than
silent, so the upgrade logs an INFO naming the ids. The ids are **measured**,
not hard-coded: on any other database the line still says something true
instead of making a claim about whichever batch happens to be row 33.

``batchNotes`` is not imported
------------------------------
6 live rows carry ``notes.batchNotes`` and this revision deliberately leaves
them alone. ``batches`` has no general notes column, and inventing one in the
complete phase would overlap ``conditioning_notes`` for no gain. It is its own
task, GitHub #403, with its own column and its own backfill.

Why this downgrade is exact, unlike ``0065``'s
----------------------------------------------
The downgrade clears a column only where the stored value still **equals** what
``_desired_values`` would compute from that row's own ``brewfather_data``. A
note the brewer has since edited through the complete card, or a rating typed onto
a batch that was never imported, is left alone -- a downgrade must not destroy
data newer than itself.

Because ``brewfather_data`` is never touched, a full
``downgrade 0066_batch_conditioning_cols`` restores the database to exactly its
release-10 state: ``0067`` drops the columns, and every value this revision
wrote is still in the JSON blob it was copied from. Release 11 can therefore
roll back by **downgrade plus image**, with the one caveat that any tasting
record entered through the new card after the deploy is lost with the columns.
The pre-deploy dump is still the thing that makes that caveat recoverable.

Revision ID: 0068_batch_taste_backfill
Revises: 0067_batch_taste_cols
Create Date: 2026-10-21
"""

import json
import logging

import sqlalchemy as sa
from alembic import op

from Database.enums import TASTE_RATING_MAX, TASTE_RATING_MIN


# revision identifiers, used by Alembic.
revision = "0068_batch_taste_backfill"
down_revision = "0067_batch_taste_cols"
branch_labels = None
depends_on = None

logger = logging.getLogger("alembic.runtime.migration")

TABLE = "batches"

# Every column this revision can write, in the order it writes them. The
# downgrade walks the same list.
BACKFILLED_COLUMNS = (
    "taste_notes",
    "taste_rating",
)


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
    """A tasting note worth storing, or ``None``.

    Only a JSON string counts, and only one with something in it after
    stripping. 23 live rows hold JSON ``null`` here and none holds an empty
    string, but an empty note stored as ``''`` would render as a tasting record
    that says nothing -- which is worse than "not recorded", because it looks
    like a judgement.
    """
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def _as_rating(value):
    """A rating worth storing, or ``None``.

    The three ways this returns ``None`` are all live cases or near ones:

    - JSON ``null`` (24 rows) and a missing key -- never rated;
    - ``0`` (1 row, id 33) -- indistinguishable from never rated on a 0-100
      scale, so NULL, per design note 3.4 and ``ck_batches_taste_rating``;
    - anything out of 1..100, a non-number, or a bool. A bool is an ``int`` in
      Python, so ``True`` would otherwise be stored as a rating of 1.

    A float is rounded rather than refused -- Brewfather's own values are
    whole, but a 4.5 arriving from somewhere means "between 4 and 5" and
    half of a judgement is better kept than dropped. ``SMALLINT`` cannot hold
    it unrounded in any case.
    """
    if value is None or isinstance(value, bool):
        return None
    if not isinstance(value, (int, float)):
        return None
    try:
        rating = int(round(float(value)))
    except (TypeError, ValueError, OverflowError):
        return None
    if rating < TASTE_RATING_MIN or rating > TASTE_RATING_MAX:
        return None
    return rating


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

    taste_notes = _as_notes(notes.get("tasteNotes"))
    if taste_notes is not None:
        values["taste_notes"] = taste_notes

    taste_rating = _as_rating(notes.get("tasteRating"))
    if taste_rating is not None:
        values["taste_rating"] = taste_rating

    return values


def _is_refused_zero(blob) -> bool:
    """Did this row carry a Brewfather rating of exactly 0?

    Measured per row rather than asserted about a hard-coded id, so the log
    line says something true on any database. On live this is one row, id 33.
    """
    notes = _as_dict(blob).get("notes") or {}
    value = notes.get("tasteRating")
    if value is None or isinstance(value, bool):
        return False
    if not isinstance(value, (int, float)):
        return False
    try:
        return int(round(float(value))) == 0
    except (TypeError, ValueError, OverflowError):
        return False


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
    refused_zero_ratings = []

    for row in _rows(bind):
        desired = _desired_values(row["brewfather_data"])
        # Only where the column is still NULL: that is what makes a re-run a
        # no-op and what stops this from overwriting anything a brewer has
        # since typed into the complete card.
        assignments = {
            column: value
            for column, value in desired.items()
            if row[column] is None
        }

        if _is_refused_zero(row["brewfather_data"]) and row["taste_rating"] is None:
            refused_zero_ratings.append(row["id"])

        if not assignments:
            continue
        _update(bind, row["id"], assignments)
        rows_touched += 1
        for column in assignments:
            per_column[column] += 1

    if refused_zero_ratings:
        logger.info(
            "0068: %s batch(es) carry a Brewfather tasteRating of 0 and are "
            "left unrated, because 0 and \"never rated\" are the same thing on "
            "a 0-100 scale (ids: %s)",
            len(refused_zero_ratings),
            ", ".join(str(batch_id) for batch_id in refused_zero_ratings),
        )

    logger.info(
        "0068: filled taste columns on %s batches (%s)",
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

    For every batch, each taste column is set back to NULL **if and only if**
    its stored value still equals what ``_desired_values`` would compute from
    that row's ``brewfather_data``. A note or rating a brewer has since edited
    through the complete card -- or one on a batch that was never imported from
    Brewfather -- is left alone, because a downgrade must not destroy data
    newer than itself.

    It does **not** touch ``brewfather_data`` (the upgrade never read it for
    anything but a copy), ``status``, ``batch_workflow_history`` or
    ``batch_tasks``. Nothing in this revision writes those.

    ``0067``'s downgrade drops both columns one step later, so a full
    ``downgrade 0066_batch_conditioning_cols`` removes the taste data whether
    this step cleared it or not. This step exists so that stopping at ``0067``
    is a defined state rather than "the columns are there, full of values whose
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
        "0068 downgrade: cleared backfilled taste values on %s batches",
        cleared_rows,
    )
