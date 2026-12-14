"""Inside the brew-day steps: leftovers, a spill, the pre-boil gravity (#457).

``0082`` gave the brew day a chain of volumes, and one loss between each two.
The owner's own list of where the wort goes is longer than four steps --
"hoses, the bottom sludge of the fermenter, evaporation, chiller and
occasional spills, when taking out the mash basket" -- so five nullable
columns on ``batches`` split the steps into those parts:

===========================  ================================================
``kettle_left_volume_l``     left in the kettle after the transfer: splits
                             trub from "chiller, hoses and transfer"
``fermenter_left_volume_l``  left in the fermenter after packaging: the sludge
``spilled_volume_l``         a spill, in litres
``spilled_step``             where: ``mash`` / ``boil`` / ``kettle`` /
                             ``ferment`` (NULL reads as the mash)
``pre_boil_gravity``         SG in the kettle before the boil: the mash
                             efficiency measured where it happens
===========================  ================================================

As in ``0082``: ``double precision`` like the volumes they are subtracted
from, every losses figure derived on read (``modules/brew_losses.py``), and
**nothing backfilled** -- no batch ever recorded these, and a number invented
for one would read as a measurement. No CHECK constraint: the write schema
holds the bounds (volumes above 0 and at most 2000 L, a gravity from 0.98 to
1.25, the step one of four words), and the derivation treats a stored value
that is not a positive number as not recorded.

Safe to re-run: a column that is already there is not added again. Five
``ADD COLUMN ... NULL`` with no default, which PostgreSQL does without
rewriting the table.

The downgrade drops the five -- and with them anything recorded since the
upgrade, which the previous release has no column for. It logs how many
batches held something, so a rollback that discards a brewer's numbers says
so; the pre-deploy dump still has them.

Revision ID: 0094_brewday_volumes
Revises: 0093_product_taxonomy
Create Date: 2026-12-13
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0094_brewday_volumes"
down_revision = "0093_product_taxonomy"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

# In the order they are added; the downgrade goes the other way.
COLUMNS = (
    ("kettle_left_volume_l", sa.Float()),
    ("fermenter_left_volume_l", sa.Float()),
    ("spilled_volume_l", sa.Float()),
    ("spilled_step", sa.String(16)),
    ("pre_boil_gravity", sa.Float()),
)
NAMES = tuple(name for name, _ in COLUMNS)


def _columns(insp, table: str) -> set:
    if not insp.has_table(table):
        return set()
    return {column["name"] for column in insp.get_columns(table)}


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table("batches"):
        return
    present = _columns(insp, "batches")
    for name, type_ in COLUMNS:
        if name not in present:
            op.add_column("batches", sa.Column(name, type_, nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    present = [name for name in NAMES if name in _columns(insp, "batches")]
    if not present:
        return

    held = bind.execute(
        sa.text(
            "SELECT count(*) FROM batches WHERE "  # nosec B608 # columns come from the NAMES constant
            + " OR ".join('"%s" IS NOT NULL' % name for name in present)
        )
    ).scalar()
    if held:
        log.warning(
            "0094 downgrade: %d batch(es) had leftovers, a spill or a pre-boil "
            "gravity recorded; they go with the columns (the pre-deploy dump "
            "has them)",
            held,
        )

    for name in reversed(present):
        op.drop_column("batches", name)
