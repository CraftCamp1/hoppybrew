"""The volume at each step of the brew day (#457).

Four nullable ``double precision`` columns on ``batches``, in litres:

=========================  ==================================================
``water_in_volume_l``      strike plus sparge water: what went into the mash
``pre_boil_volume_l``      into the kettle, before the boil
``post_boil_volume_l``     in the kettle at the end of the boil
``fermenter_volume_l``     into the fermenter
=========================  ==================================================

With ``packaged_volume_l`` (``0064``) they make a chain of five, and each loss
-- grain absorption and deadspace, evaporation, trub/chiller/hoses, fermenter
sludge -- is the difference between two neighbours. The losses are computed on
read (``modules/brew_losses.py``) and deliberately have no columns: a stored
difference drifts from the two numbers it came from.

``double precision`` rather than ``NUMERIC``: these are measurements, like
``packaged_volume_l`` and ``batch_size`` that they are subtracted from, not
money (``0080`` made only prices ``NUMERIC``). One type across the chain keeps
the subtraction in one arithmetic.

**Nothing is backfilled.** Every existing batch gets NULL in all four, which
the batch page reads as "not recorded". The Brewfather import does carry two
candidates in ``brewfather_data.measured`` -- ``measuredBoilSize`` (pre-boil,
on 21 of live's batches) and ``measuredBatchSize`` (into the fermenter, on 15)
-- but Brewfather can pre-fill its "measured" boxes with the recipe's planned
values (one of each matches its recipe exactly), and a planned number in a
column that means "measured" is the 0 L evaporation of the Brewfather import
over again. Which of them were really measured is the brewer's call, not a
migration's, so they stay where they are and he enters his own.

No constraint either. The write schema refuses 0, negatives and anything over
2000 L; a CHECK would add a second definition of a valid volume to keep in
step with it, and the derivation already treats a stored value that is not a
positive number as not recorded.

Safe to re-run: a column that is already there is not added again. Four
``ADD COLUMN ... NULL`` with no default, which PostgreSQL does without
rewriting the table, under a lock held for milliseconds.

The downgrade drops the four columns -- and with them any volumes recorded
since the upgrade, which the previous release has no column for. It logs how
many batches had at least one, so a rollback that discards a brewer's numbers
says so; the pre-deploy dump still has them.

Revision ID: 0082_brew_day_volumes
Revises: 0081_recipe_audit_cols
Create Date: 2026-12-08
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0082_brew_day_volumes"
down_revision = "0081_recipe_audit_cols"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

# Brew-day order, which is also the order they are added in.
VOLUME_COLUMNS = (
    "water_in_volume_l",
    "pre_boil_volume_l",
    "post_boil_volume_l",
    "fermenter_volume_l",
)


def _columns(insp, table: str) -> set:
    if not insp.has_table(table):
        return set()
    return {column["name"] for column in insp.get_columns(table)}


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table("batches"):
        return
    present = _columns(insp, "batches")
    for column in VOLUME_COLUMNS:
        if column not in present:
            op.add_column("batches", sa.Column(column, sa.Float(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    present = [c for c in VOLUME_COLUMNS if c in _columns(insp, "batches")]
    if not present:
        return

    held = bind.execute(
        sa.text(
            "SELECT count(*) FROM batches WHERE "  # nosec B608 # columns come from the VOLUME_COLUMNS constant
            + " OR ".join('"%s" IS NOT NULL' % column for column in present)
        )
    ).scalar()
    if held:
        log.warning(
            "0082 downgrade: %d batch(es) had brew-day volumes recorded; they "
            "go with the columns (the pre-deploy dump has them)",
            held,
        )

    # Reverse order, so a half-finished downgrade is the mirror of a
    # half-finished upgrade.
    for column in reversed(present):
        op.drop_column("batches", column)
