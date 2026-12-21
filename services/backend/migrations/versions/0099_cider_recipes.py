"""Cider recipes: juice columns on fermentables, a beverage type on styles.

What a cider recipe needs that a beer recipe did not (docs/beverage-types.md).

``recipe_fermentables`` gains three nullable columns::

    amount_is_weight  BOOLEAN   -- False: the amount is litres (juice)
    pasteurised       BOOLEAN   -- juice: heat treated
    has_preservatives BOOLEAN   -- juice: the label lists sorbate or benzoate

``inventory_fermentables`` (a batch's own copy of the rows) already has
``amount_is_weight`` and gains the other two, so the copy loses nothing.

All NULL on every existing row, and NULL means what it meant before the
column existed: the amount is kilograms, and nothing is said about
pasteurising or preservatives. No existing value is read or written.

``beer_styles`` gains::

    beverage_type VARCHAR(16) NOT NULL DEFAULT 'beer'

with a CHECK (``ck_beer_styles_beverage_type``) holding it to
``Database.enums.BEVERAGE_TYPES``, as ``0097_beverage_type`` did for recipes
and batches. Existing styles become beer through the default, and then the
ones listed under a cider heading -- the World Beer Cup's "Cider Styles" --
are tagged ``cider``: the rows whose ``subcategory`` contains one of
``modules.beverage_types.CIDER_STYLE_HEADING_WORDS``. That is the rule a
later import or refresh applies to a new style, so both agree.

The CHECK is PostgreSQL-only, on the ``0064_batch_packaging_cols``
precedent; SQLite never runs migrations here.

Safe to re-run: a column or constraint that is there already is left alone,
and tagging a style that is tagged already changes nothing.

The downgrade drops what was added. A juice row keeps its amount but no
longer says it is litres, and a style no longer says it is a cider style;
how many rows that concerns is logged first.

If another revision is merged on top of ``0098_packaged_co2_volumes``
before this one, only ``down_revision`` below changes: point it at that
revision. The test for this revision reads its parent from here.

Revision ID: 0099_cider_recipes
Revises: 0098_packaged_co2_volumes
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
from modules.beverage_types import CIDER_STYLE_HEADING_WORDS


# revision identifiers, used by Alembic.
revision = "0099_cider_recipes"
down_revision = "0098_packaged_co2_volumes"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

# (table, the nullable BOOLEAN columns it gains)
FLAG_COLUMNS = (
    ("recipe_fermentables", ("amount_is_weight", "pasteurised", "has_preservatives")),
    ("inventory_fermentables", ("pasteurised", "has_preservatives")),
)

STYLES = "beer_styles"
STYLE_COLUMN = "beverage_type"
STYLE_CHECK = "ck_beer_styles_beverage_type"
CIDER = "cider"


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


def _cider_heading_filter():
    """``lower(subcategory) LIKE '%cider%' OR ...`` and its parameters."""
    clauses = []
    params = {}
    for index, word in enumerate(CIDER_STYLE_HEADING_WORDS):
        key = f"word_{index}"
        clauses.append(f"lower(subcategory) LIKE :{key}")
        params[key] = f"%{word}%"
    return " OR ".join(clauses), params


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    for table, columns in FLAG_COLUMNS:
        have = _columns(insp, table)
        if not have:
            continue
        for column in columns:
            if column not in have:
                op.add_column(table, sa.Column(column, sa.Boolean(), nullable=True))

    if not insp.has_table(STYLES):
        return
    if STYLE_COLUMN not in _columns(insp, STYLES):
        op.add_column(
            STYLES,
            sa.Column(
                STYLE_COLUMN,
                sa.String(BEVERAGE_TYPE_LENGTH),
                nullable=False,
                server_default=DEFAULT_BEVERAGE_TYPE,
            ),
        )

    where, params = _cider_heading_filter()
    tagged = bind.execute(
        sa.text(
            f'UPDATE "{STYLES}" SET "{STYLE_COLUMN}" = :cider '  # nosec B608
            f'WHERE ({where}) AND "{STYLE_COLUMN}" <> :cider'
        ),
        {"cider": CIDER, **params},
    ).rowcount
    if tagged:
        log.info("0099: tagged %d style(s) as cider styles", tagged)

    if bind.dialect.name != "postgresql":
        return
    # After the column, never before. A fresh inspector, so it sees it.
    if STYLE_CHECK not in _checks(sa.inspect(bind), STYLES):
        op.create_check_constraint(
            STYLE_CHECK, STYLES, in_list(STYLE_COLUMN, BEVERAGE_TYPES)
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if STYLE_COLUMN in _columns(insp, STYLES):
        held = bind.execute(
            sa.text(
                f'SELECT count(*) FROM "{STYLES}" '  # nosec B608
                f'WHERE "{STYLE_COLUMN}" <> :d'
            ),
            {"d": DEFAULT_BEVERAGE_TYPE},
        ).scalar()
        if held:
            log.warning(
                "0099 downgrade: %d style(s) are not %s styles; they keep "
                "their row and lose the column that says so",
                held,
                DEFAULT_BEVERAGE_TYPE,
            )
        if bind.dialect.name == "postgresql" and STYLE_CHECK in _checks(insp, STYLES):
            op.drop_constraint(STYLE_CHECK, STYLES, type_="check")
        with op.batch_alter_table(STYLES) as batch:
            batch.drop_column(STYLE_COLUMN)

    if "amount_is_weight" in _columns(insp, "recipe_fermentables"):
        litres = bind.execute(
            sa.text(
                "SELECT count(*) FROM recipe_fermentables "
                "WHERE amount_is_weight IS FALSE"
            )
        ).scalar()
        if litres:
            log.warning(
                "0099 downgrade: %d recipe fermentable(s) are measured in "
                "litres; they keep their amount and lose the column that "
                "says so",
                litres,
            )

    for table, columns in reversed(FLAG_COLUMNS):
        have = _columns(insp, table)
        present = [column for column in reversed(columns) if column in have]
        if not present:
            continue
        with op.batch_alter_table(table) as batch:
            for column in present:
                batch.drop_column(column)
