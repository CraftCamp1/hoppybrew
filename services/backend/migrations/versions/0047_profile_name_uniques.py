"""Enforce unique mash and fermentation profile names (#224, partial).

Both model docstrings have long promised it ("The ... profile NAME needs to be
unique.") but only ``EquipmentProfiles`` ever declared it, so a boot-time
consolidation pass stood in for the database guarantee. #219 T3 removed that
pass from startup; this makes the database do the job once.

**Water profiles are deliberately out of scope.** ``water`` is per-recipe
(``water.recipe_id`` FK; the Brewfather importer appends per-recipe
"Source water" / "Target water" rows with no uniqueness), so a global
``UniqueConstraint("name", "profile_type")`` would break multi-recipe imports
and fail on any database with two or more imported recipes. Per-recipe water
uniqueness is a separate design - see #224.

This migration does **not** clean data. #296's version of it merged
value-identical profiles onto the lowest-id survivor, deleting the others and
re-pointing batches, and then renamed any remaining collision with a " (N)"
suffix. Its merge signature did not include the name, so two profiles the user
had deliberately named differently and filled identically were silently merged
into one - the same deletion of user data that finding F2 flagged in
``consolidate_duplicate_profiles`` and that T3 removed from startup. Instead
this fails with the colliding names and leaves the decision to the person who
created them.

Measured on a copy of live before shipping: ``mash`` 25 rows / 25 distinct
names, ``fermentation_profiles`` 27 rows / 27 distinct names, no NULL names, and
0 value-identical groups in either table. So live gets both constraints with no
row changes at all.

Revision ID: 0047_profile_name_uniques
Revises: 0046_batches_status_check
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0047_profile_name_uniques"
down_revision = "0046_batches_status_check"
branch_labels = None
depends_on = None


# (constraint_name, table)
_UNIQUES = [
    ("uq_mash_name", "mash"),
    ("uq_fermentation_profiles_name", "fermentation_profiles"),
]


def _has_unique(bind, table: str, name: str) -> bool:
    insp = sa.inspect(bind)
    existing = {uc["name"] for uc in insp.get_unique_constraints(table)}
    # PostgreSQL also surfaces unique constraints as indexes; check both.
    existing |= {index["name"] for index in insp.get_indexes(table)}
    return name in existing


def _assert_names_unique(bind, table: str) -> None:
    """Fail with the colliding names rather than deleting or renaming rows.

    NULL names are skipped: a UNIQUE constraint permits any number of them.
    """
    duplicates = bind.execute(
        sa.text(
            "SELECT name, count(*) AS n FROM {table} "  # nosec B608 # table is one of this migration's own constant table names
            "WHERE name IS NOT NULL GROUP BY name HAVING count(*) > 1 "
            "ORDER BY name".format(table=table)
        )
    ).fetchall()
    if duplicates:
        listed = ", ".join(
            "{name!r} x{n}".format(name=row[0], n=row[1]) for row in duplicates
        )
        raise RuntimeError(
            "Cannot make {table}.name unique: these names are used more than "
            "once ({listed}). Rename or delete the duplicates in the app, then "
            "run the upgrade again. This migration will not merge or rename "
            "your profiles for you.".format(table=table, listed=listed)
        )


def upgrade() -> None:
    bind = op.get_bind()
    for name, table in _UNIQUES:
        if _has_unique(bind, table, name):
            continue
        _assert_names_unique(bind, table)
        op.create_unique_constraint(name, table, ["name"])


def downgrade() -> None:
    bind = op.get_bind()
    for name, table in reversed(_UNIQUES):
        if _has_unique(bind, table, name):
            op.drop_constraint(name, table, type_="unique")
