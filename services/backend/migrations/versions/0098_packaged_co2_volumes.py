"""The CO2 in the beer at packaging, as the brewer knows it (release 2.4.0).

The conditioning page estimates how carbonated a kegged or bottled beer is
by now. The estimate starts from the CO2 fermentation left in the beer, which
it works out from the warm end of fermentation and the fermenter's pressure
(``modules/carbonation_estimate``). A brewer who knows better -- the beer was
spunded, or held under CO2 through the cold crash -- can say so, and this
column is where that figure is kept.

One nullable ``Float`` on ``batches``, with no default and no backfill:
``NULL`` means "use the estimate", which is what every existing batch gets.
No CHECK constraint: the bound (0 to 6 volumes) is the write schema's, like
``target_co2_volumes`` beside it.

Safe to re-run: a column that is already there is not added again.

The downgrade drops the column, and with it any figure typed in since. It
logs how many batches held one, so a rollback that discards a brewer's number
says so.

Revision ID: 0098_packaged_co2_volumes
Revises: 0097_beverage_type
Create Date: 2026-12-21
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0098_packaged_co2_volumes"
down_revision = "0097_beverage_type"
branch_labels = None
depends_on = None


log = logging.getLogger("alembic.runtime.migration")

COLUMN = "packaged_co2_volumes"


def _has_column(insp) -> bool:
    if not insp.has_table("batches"):
        return False
    return COLUMN in {column["name"] for column in insp.get_columns("batches")}


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table("batches") or _has_column(insp):
        return
    op.add_column("batches", sa.Column(COLUMN, sa.Float(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    if not _has_column(sa.inspect(bind)):
        return
    held = bind.execute(
        sa.text("SELECT count(*) FROM batches WHERE packaged_co2_volumes IS NOT NULL")
    ).scalar()
    if held:
        log.warning(
            "0098 downgrade: %d batch(es) had their CO2 at packaging typed in; "
            "the figure goes with the column",
            held,
        )
    op.drop_column("batches", COLUMN)
