"""``beverage_type`` on recipes and batches (docs/beverage-types.md).

HoppyBrew made beer only. From this revision a recipe and a batch each say
what they make, so that cider -- and later mead, wine or perry -- can share
the batch model, the fermentation tracking and the packaging that beer uses,
and differ only in the steps around them.

Two columns, the same on both tables::

    beverage_type VARCHAR(16) NOT NULL DEFAULT 'beer'

and a CHECK on each (``ck_recipes_beverage_type``,
``ck_batches_beverage_type``) holding the value to
``Database.enums.BEVERAGE_TYPES``.

Existing rows become beer, which is what every one of them is. The server
default does that as the column is added -- PostgreSQL fills a constant
default without rewriting the table -- so there is no separate backfill
statement and no moment at which a row has no type. Nothing else on either
table is read or written.

The default stays on the column afterwards. Every path that creates a recipe
or a batch without naming a type (the BeerXML and Brewfather imports, the
seeds, hand-run SQL) keeps working unchanged and makes a beer.

The CHECKs are PostgreSQL-only, on the ``0064_batch_packaging_cols``
precedent: adding a CHECK to an existing table on SQLite means recreating the
table from reflected metadata, which would drop the CHECKs it already has.
SQLite never runs migrations here (``modules.schema_manager`` uses
``create_all``), and the models declare both CHECKs from the same tuple this
file reads.

Safe to re-run: a column or a constraint that is there already is left alone.

The downgrade drops the two CHECKs and the two columns, which is all this
revision added. A recipe or a batch that is not a beer keeps its row but
loses the one column that says so; how many there were is logged first.

If another revision is merged on top of ``0096`` before this one, only
``down_revision`` below changes: point it at that revision. The test for this
revision reads its parent from here.

Revision ID: 0097_beverage_type
Revises: 0096_packaging_into_conditioning
Create Date: 2026-12-21
"""

import logging

import sqlalchemy as sa
from alembic import op

from Database.enums import (
    BEVERAGE_TYPE_LENGTH,
    BEVERAGE_TYPES,
    DEFAULT_BEVERAGE_TYPE,
    in_list,
)


# revision identifiers, used by Alembic.
revision = "0097_beverage_type"
down_revision = "0096_packaging_into_conditioning"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

COLUMN = "beverage_type"

# (table, CHECK constraint name)
TABLES = (
    ("recipes", "ck_recipes_beverage_type"),
    ("batches", "ck_batches_beverage_type"),
)


def _columns(insp, table: str) -> set:
    if not insp.has_table(table):
        return set()
    return {column["name"] for column in insp.get_columns(table)}


def _checks(insp, table: str) -> set:
    """Names of the CHECK constraints on ``table`` (PostgreSQL only)."""
    if not insp.has_table(table):
        return set()
    return {
        constraint["name"]
        for constraint in insp.get_check_constraints(table)
        if constraint.get("name")
    }


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    for table, _constraint in TABLES:
        if not insp.has_table(table) or COLUMN in _columns(insp, table):
            continue
        op.add_column(
            table,
            sa.Column(
                COLUMN,
                sa.String(BEVERAGE_TYPE_LENGTH),
                nullable=False,
                server_default=DEFAULT_BEVERAGE_TYPE,
            ),
        )

    if bind.dialect.name != "postgresql":
        return

    # After the columns, never before: a CHECK naming a column that does not
    # exist yet is an error. A fresh inspector, so it sees them.
    insp = sa.inspect(bind)
    for table, constraint in TABLES:
        if COLUMN not in _columns(insp, table) or constraint in _checks(insp, table):
            continue
        op.create_check_constraint(
            constraint, table, in_list(COLUMN, BEVERAGE_TYPES)
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    for table, constraint in reversed(TABLES):
        if COLUMN not in _columns(insp, table):
            continue

        query = 'SELECT count(*) FROM "{t}" WHERE "{c}" <> :d'  # nosec B608
        held = bind.execute(
            sa.text(query.format(t=table, c=COLUMN)), {"d": DEFAULT_BEVERAGE_TYPE}
        ).scalar()
        if held:
            log.warning(
                "0097 downgrade: %d %s row(s) are not %s; they keep their row "
                "and lose the column that says so",
                held,
                table,
                DEFAULT_BEVERAGE_TYPE,
            )

        if bind.dialect.name == "postgresql" and constraint in _checks(insp, table):
            op.drop_constraint(constraint, table, type_="check")
        with op.batch_alter_table(table) as batch:
            batch.drop_column(COLUMN)
