"""Recipes get ``created_at`` / ``updated_at``; the dead ``beer_styles.created_by`` goes (#318, #446).

Two small schema changes that share a release, so they share a revision.

**1. ``recipes.created_at`` and ``recipes.updated_at`` (#318).** The core
table of the app had no audit columns at all. Both are ``timestamptz`` -- an
instant, not a wall clock in some unstated zone -- and both are nullable.

*What existing rows get.* Nothing that is not known:

- ``updated_at`` stays NULL on every existing row. Nobody recorded when a
  recipe was last edited, so there is nothing to put there until the next
  edit puts the real time in.
- ``created_at`` stays NULL **unless the row can be dated from the database
  itself**. One source qualifies: a ``water`` row whose ``recipe_id`` is this
  recipe. ``water.recipe_id`` has exactly one writer in the history of the
  repository, the Brewfather importer, and it builds those rows on the recipe
  object before the recipe is first flushed -- so the water row and the recipe
  row are inserted by the same transaction, and ``water.created_at``
  (``DEFAULT now()``, which is the transaction's start time) is when the
  recipe arrived. The API has never accepted a ``recipe_id`` on a water
  profile, a clone does not copy them, and deleting a recipe only ever
  *detaches* them (``modules/recipe_ownership.py``), so a water row cannot
  have been pointed at a recipe after the fact.

  That is the time the recipe was **added to this install**, which is what the
  column means from now on too; it is not when the recipe was first written
  in the program it was imported from.

*What was looked at and not used.* ``batches.created_at`` would date an
``is_batch`` copy, since ``create_batch`` writes both rows in one request. But
that column is naive ``datetime.now`` and can be set by hand, and on live the
one batch-copy recipe without a water row belongs to a batch whose
``created_at`` is a round ``12:00:00`` two days before its ``updated_at`` --
typed, not recorded. A date that might have been typed is an invented date
with extra steps, so that row stays NULL. ``recipe_versions`` and
``recipe_attachments`` only say the recipe existed *by* then.

*Measured on the newest backup of live, restored into a throwaway server:* 65
recipes; 64 dated from ``water``, all to the same instant (one import, one
transaction; the 32 that are batch copies have a ``batches.created_at`` within
13 seconds of it, from a different clock, which is the corroboration); 1 left
NULL. Every pre-existing column of every row has the same checksum before and
after, and after a downgrade and a second upgrade.

*How the naive water value is read.* ``water.created_at`` is ``timestamp
without time zone`` filled by PostgreSQL's ``now()``, i.e. the instant
rendered in the server's ``TimeZone`` setting. It is read back through that
same setting (``AT TIME ZONE current_setting('TimeZone')``), which returns the
instant that was written. ``0052`` said ``AT TIME ZONE 'UTC'`` outright, and
was right to: its values came from the *application's* clock. These came from
the database's, so the database's own zone is the one that undoes the
rendering. On live that setting is UTC and the two readings are the same.

*The defaults are added after the rows are dealt with.* ``ADD COLUMN ...
DEFAULT now()`` would stamp every existing recipe with the moment of the
deploy -- exactly the invented date this refuses to write. So the columns are
added bare, the datable rows are dated, and only then is ``DEFAULT now()`` set,
which applies to rows inserted from here on. ``updated_at`` is maintained by
the application (``onupdate`` on the model, plus ``touch_recipe`` for edits
that only change ingredient rows); there is no trigger.

**2. ``beer_styles.created_by`` is dropped (#446).** An unconstrained INTEGER
"reserved for a future user reference". Nothing in the application ever wrote
it and nothing read it except the response schema passing the NULL along; live
has 416 styles and 0 values. An integer that looks like a foreign key to
``user`` and is not one is worse than no column -- the next "like the owner
column" feature would join it and get nothing. If a database somewhere does
hold values in it (only hand-written SQL could have put them there), the count
is logged before the column goes; the pre-deploy dump has them.

Safe to re-run: a column that is already there is not added again, only rows
whose ``created_at`` is still NULL are dated, setting a default twice is a
no-op, and a column that is already gone is not dropped again.

The downgrade drops the two recipe columns -- and with them whatever they had
recorded since the upgrade, which the previous release has no column for --
and puts ``beer_styles.created_by`` back as the nullable INTEGER it was. An
upgrade after that dates the same rows to the same instant again.

Five ``ALTER TABLE`` statements, none of which rewrites a table, and one
``UPDATE`` over ``recipes``. On the restored copy the whole revision took
0.28 s, the downgrade 0.27 s.

One visible side effect: the ``UPDATE`` rewrites the rows it dates, so a
query over ``recipes`` with no ``ORDER BY`` can return them in a different
order afterwards -- as it can after any edit of a recipe.

Revision ID: 0081_recipe_audit_cols
Revises: 0080_money_numeric
Create Date: 2026-12-08
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0081_recipe_audit_cols"
down_revision = "0080_money_numeric"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

_AUDIT_COLUMNS = ("created_at", "updated_at")


def _columns(insp, table: str) -> set:
    if not insp.has_table(table):
        return set()
    return {column["name"] for column in insp.get_columns(table)}


def _date_recipes_from_their_water_rows(bind) -> int:
    """Fill ``recipes.created_at`` where an importer-written water row dates it.

    Only rows that are still NULL, so a second run changes nothing and a row
    the application has stamped since is never overwritten. Returns the number
    of recipes dated.
    """
    if bind.dialect.name == "postgresql":
        # The naive value is the server's rendering of ``now()``; see the
        # module docstring for why it is read back through the same setting.
        first_seen = "w.first_at AT TIME ZONE current_setting('TimeZone')"
    else:
        # SQLite has one timestamp representation and no zone to attach.
        first_seen = "w.first_at"
    result = bind.execute(
        sa.text(
            "UPDATE recipes SET created_at = ("  # nosec B608 # first_seen is one of two constant SQL fragments
            "  SELECT {first_seen} FROM ("
            "    SELECT recipe_id, MIN(created_at) AS first_at FROM water"
            "    WHERE recipe_id IS NOT NULL AND created_at IS NOT NULL"
            "    GROUP BY recipe_id"
            "  ) w WHERE w.recipe_id = recipes.id"
            ") "
            "WHERE created_at IS NULL AND EXISTS ("
            "  SELECT 1 FROM water w2"
            "  WHERE w2.recipe_id = recipes.id AND w2.created_at IS NOT NULL"
            ")".format(first_seen=first_seen)
        )
    )
    return result.rowcount or 0


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    # --- recipes.created_at / updated_at (#318) ---------------------------
    if insp.has_table("recipes"):
        present = _columns(insp, "recipes")
        for column in _AUDIT_COLUMNS:
            if column not in present:
                # Bare on purpose: a default here would be written into every
                # existing row.
                op.add_column(
                    "recipes",
                    sa.Column(column, sa.DateTime(timezone=True), nullable=True),
                )

        water = _columns(insp, "water")
        if {"recipe_id", "created_at"} <= water:
            dated = _date_recipes_from_their_water_rows(bind)
            log.info(
                "0081: recipes.created_at filled for %d row(s) from their "
                "importer-written water rows; the rest stay NULL",
                dated,
            )

        if bind.dialect.name == "postgresql":
            # For rows inserted from now on. SQLite cannot alter a default,
            # and does not need to: a SQLite database is built from the
            # models, which declare it.
            for column in _AUDIT_COLUMNS:
                op.execute(
                    'ALTER TABLE recipes ALTER COLUMN "%s" SET DEFAULT now()' % column
                )

    # --- beer_styles.created_by (#446) ------------------------------------
    if "created_by" in _columns(insp, "beer_styles"):
        held = bind.execute(
            sa.text("SELECT count(*) FROM beer_styles WHERE created_by IS NOT NULL")
        ).scalar()
        if held:
            log.warning(
                "0081: beer_styles.created_by held %d value(s) that no version "
                "of the application wrote or read; they go with the column",
                held,
            )
        op.drop_column("beer_styles", "created_by")


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if insp.has_table("beer_styles") and "created_by" not in _columns(
        insp, "beer_styles"
    ):
        op.add_column(
            "beer_styles", sa.Column("created_by", sa.Integer(), nullable=True)
        )

    present = _columns(insp, "recipes")
    # Reverse order, so a half-finished downgrade is the mirror of a
    # half-finished upgrade.
    for column in reversed(_AUDIT_COLUMNS):
        if column in present:
            op.drop_column("recipes", column)
