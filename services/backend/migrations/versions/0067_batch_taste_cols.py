"""batches: the two complete-phase taste columns, and their CHECK (#368 T7d).

The complete phase is the one that recorded nothing and
*showed* nothing: ``BatchCompletedPhase.vue`` was 37 lines of placeholder text
above an archive button, and the tasting notes the brewer wrote in Brewfather have
been sitting inside ``brewfather_data.notes`` since the 2026-04-21 import
without a single screen in the app displaying them.

The two, both ``nullable=True``:

- ``taste_notes`` (TEXT) -- free text, 10 live rows to recover.
- ``taste_rating`` (SMALLINT) -- **out of 100, not out of 5**, with a CHECK
  constraining it to 1..100.

Why 0-100 and why the floor is 1
--------------------------------
0-100 is the scale the data is already on: live's nine Brewfather ratings are
100 (x5), 81, 21, 3 and 0. Rescaling those onto a 1-5 star control would have
invented precision the brewer never gave and lost the difference between a 21 and
a 3.

The floor is 1 rather than 0 because on a 0-100 scale a stored 0 cannot be told
apart from "never rated", and the house rule is that a missing value is never
shown as 0. NULL is the one representation of unrated and the CHECK is what
keeps it the only one. It matters immediately: one live row (id 33) carries a
Brewfather rating of exactly 0, and ``0068`` leaves it NULL for this reason --
so a CHECK that admitted 0 would have let a later bulk update or import create
the ambiguity this release went out of its way to avoid.

``SMALLINT`` rather than ``FLOAT``: a rating is a whole number out of a
hundred, and a stored 83.47 would be false precision about a judgement made by
drinking a beer. SQLAlchemy's ``SmallInteger`` renders ``SMALLINT`` on
PostgreSQL and ``SMALLINT`` on SQLite (where it is an integer affinity), so the
model and the migration agree on both.

Why the CHECK is PostgreSQL-only here
-------------------------------------
Same reason as ``0064``'s three: SQLite cannot add a CHECK to an existing
table, so Alembic's batch mode would recreate ``batches`` -- and a recreation
does not carry the existing CHECK constraints, so it would silently drop
``ck_batches_status`` (added by ``0046``, #227) in order to add this one.
Losing a constraint to gain one is not a trade worth making, and live is
PostgreSQL. The ``batches`` model declares the constraint, so a SQLite test
database gets it from ``create_all`` instead, and the two agree because both
render it from ``nullable_between`` and the same ``TASTE_RATING_MIN``/``MAX``
pair.

**On live this touches 0 rows.** 34 batches, two metadata-only
``ADD COLUMN ... NULL`` statements, one ``ADD CONSTRAINT`` over a pair of
all-NULL columns. ``0068`` is the revision that writes data; one job per
revision, as ``0064``/``0065`` established.

Guarded per column and per constraint off the inspector, so a re-run or a
partially applied migration is a no-op rather than an error.

Rollback: ``ADD COLUMN NULL`` plus a CHECK, so this step alone rolls back by
image. ``0068`` writes rows, and the two ship together in release 11, so treat
the **release** as dump-plus-image -- see ``0068``'s own note, which measures
why its downgrade is in fact exact.

Revision ID: 0067_batch_taste_cols
Revises: 0066_batch_conditioning_cols
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op

from Database.enums import (
    TASTE_RATING_MAX,
    TASTE_RATING_MIN,
    nullable_between,
)


# revision identifiers, used by Alembic.
revision = "0067_batch_taste_cols"
down_revision = "0066_batch_conditioning_cols"
branch_labels = None
depends_on = None

TABLE = "batches"

COLUMNS = (
    ("taste_notes", sa.Text()),
    ("taste_rating", sa.SmallInteger()),
)

# (constraint_name, rendered condition)
CHECKS = (
    (
        "ck_batches_taste_rating",
        nullable_between("taste_rating", TASTE_RATING_MIN, TASTE_RATING_MAX),
    ),
)


def _existing_columns(bind) -> set:
    inspector = sa.inspect(bind)
    if not inspector.has_table(TABLE):
        return set()
    return {col["name"] for col in inspector.get_columns(TABLE)}


def _existing_checks(bind) -> set:
    """Names of the CHECK constraints already on ``batches``.

    PostgreSQL-only, which is all this is used for. Matches on name and
    nothing else, because some dialects also report unnamed NOT NULL-style
    checks here.
    """
    inspector = sa.inspect(bind)
    if not inspector.has_table(TABLE):
        return set()
    return {
        constraint["name"]
        for constraint in inspector.get_check_constraints(TABLE)
        if constraint.get("name")
    }


def upgrade() -> None:
    bind = op.get_bind()

    present = _existing_columns(bind)
    for name, type_ in COLUMNS:
        if name in present:
            continue
        op.add_column(TABLE, sa.Column(name, type_, nullable=True))

    if bind.dialect.name != "postgresql":
        return

    # After the column, never before: a CHECK naming a column that does not
    # exist yet is a syntax error, not a no-op.
    existing_checks = _existing_checks(bind)
    for constraint_name, condition in CHECKS:
        if constraint_name in existing_checks:
            continue
        op.create_check_constraint(constraint_name, TABLE, condition)


def downgrade() -> None:
    """Drop the CHECK, then the two columns.

    This returns ``batches`` to exactly its release-10 shape. Nothing else in
    the database refers to these columns, and ``0068`` never modified
    ``brewfather_data`` -- so once the columns are gone, every value ``0068``
    wrote is still sitting in the JSON blob it was copied from.

    It does mean a downgrade **discards any tasting note typed into the
    complete card** after this release shipped, which is a real loss. Dropping
    the columns is the only way to undo the column addition, so the cost is
    stated rather than designed away; ``0068``'s own downgrade is the step that
    exists for stopping one revision short without losing anything.
    """
    bind = op.get_bind()

    if bind.dialect.name == "postgresql":
        existing_checks = _existing_checks(bind)
        for constraint_name, _condition in reversed(CHECKS):
            if constraint_name not in existing_checks:
                continue
            op.drop_constraint(constraint_name, TABLE, type_="check")

    present = _existing_columns(bind)
    for name, _type in reversed(COLUMNS):
        if name not in present:
            continue
        op.drop_column(TABLE, name)
