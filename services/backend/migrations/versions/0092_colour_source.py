"""Who wrote a stored colour: three marker columns (#558).

=========================  =====================  ==========================
table                      column                 change
=========================  =====================  ==========================
``recipe_fermentables``    ``color_source``       new, VARCHAR(20) NULL
``inventory_fermentables`` ``color_source``       new, VARCHAR(20) NULL
``recipes``                ``est_color_source``   new, VARCHAR(20) NULL
=========================  =====================  ==========================

#557 (#427) made every writer put a malt colour and a recipe colour on the SRM
scale, but nothing in a row said whether it was written before or after that:
a BeerXML malt imported before #557 holds the file's Lovibond in the SRM
column, and a colour typed into the new-recipe form before #557 holds EBC in
``est_color``. From this revision on every writer names itself beside the
number (``modules.colour.COLOUR_SOURCES``: ``brewfather``, ``beerxml``,
``entered``, ``computed``, and the two ``*-repaired`` values the repair tool
writes), so a row written from now on is known to be SRM.

**No data step: every existing row gets NULL in the three columns**, and no
other column of any row changes. NULL means "written before 0092"; deciding
which of those rows are on the wrong scale, and converting them, is
``python -m tools.repair_colour_scale`` (dry run by default), not this
migration, because for some rows it is a judgement that should be read before
it is written.

The colour columns themselves are not touched here:
``recipe_fermentables.color`` and ``inventory_fermentables.color`` became
DOUBLE PRECISION in ``0089_column_types`` (#558 item 2), and every other
colour column was already Float or NUMERIC.

Safe to re-run: a column that is there already is not added again.

The downgrade drops the three columns, which is all this revision added: the
schema is ``0091``'s again and no other column changes. What the markers held
goes with them; the count of rows that held one is logged first. A colour the
repair tool converted stays converted (the tool's change is to ``color`` /
``est_color``, which the downgrade does not touch).

Revision ID: 0092_colour_source
Revises: 0091_order_vat_currency
Create Date: 2026-12-13
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0092_colour_source"
down_revision = "0091_order_vat_currency"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

#: (table, column). VARCHAR(20) is ``modules.colour.COLOUR_SOURCE_LENGTH``;
#: written out because a migration must not change when the module does.
MARKERS = (
    ("recipe_fermentables", "color_source"),
    ("inventory_fermentables", "color_source"),
    ("recipes", "est_color_source"),
)
LENGTH = 20


def _columns(insp, table: str) -> set:
    if not insp.has_table(table):
        return set()
    return {column["name"] for column in insp.get_columns(table)}


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    for table, column in MARKERS:
        if not insp.has_table(table) or column in _columns(insp, table):
            continue
        op.add_column(table, sa.Column(column, sa.String(LENGTH), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    for table, column in MARKERS:
        if column not in _columns(insp, table):
            continue
        # The table and column are module constants, not input.
        query = 'SELECT count(*) FROM "{t}" WHERE "{c}" IS NOT NULL'  # nosec B608
        held = bind.execute(sa.text(query.format(t=table, c=column))).scalar()
        if held:
            log.warning(
                "0092 downgrade: %d %s row(s) lose their %s marker",
                held,
                table,
                column,
            )
        with op.batch_alter_table(table) as batch:
            batch.drop_column(column)
