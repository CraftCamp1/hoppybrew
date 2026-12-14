"""A beer style's IBU range keeps its decimals (#550).

``beer_styles.ibu_min`` and ``ibu_max`` were the only vital statistics of a
style stored as ``INTEGER``: ABV, the gravities and both colour scales have
been NUMERIC all along. So an IBU of 7.5 -- from the Beer Styles page's CSV
import, or from a scraped guideline -- was cut to 7 on its way in (the import
read it with ``parseInt``, the schema took an ``int``, the scraper mapping
called ``int()``).

Both columns become ``NUMERIC(6, 2)``, the type the colour columns have: up to
9999.99, two decimals.

What it does to the rows already there: **nothing but the type**. ``integer ->
numeric`` is exact, so 40 is 40.00 and NULL stays NULL; no value is rounded,
clipped or filled in. A value the new column cannot hold (10000 or more, which
no IBU is) would make PostgreSQL abort the ALTER with ``numeric field
overflow``; this counts them first and stops with the number instead, before
anything has been altered. The decimals that were cut off before are not
recovered -- they were never stored -- so a style imported as 7.5 stays 7
until it is imported or refreshed again.

One small table (a few hundred styles), one ``ALTER``: the rewrite, and the
rebuild of ``idx_beer_style_ibu``, take an ACCESS EXCLUSIVE lock for
milliseconds.

Safe to re-run: a column that is already NUMERIC is left alone.

Postgres only, like ``0080``: SQLite has no ``ALTER COLUMN TYPE`` and does not
enforce a declared type, and a fresh SQLite database gets NUMERIC from the
model anyway.

The downgrade casts back to ``integer``, rounding to the nearest whole IBU
(7.5 becomes 8; ``round`` on a numeric rounds a half away from zero), and logs
how many values it had to round.

Revision ID: 0085_style_ibu_numeric
Revises: 0084_image_refresh_attempt
Create Date: 2026-12-11
"""

import logging

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "0085_style_ibu_numeric"
down_revision = "0084_image_refresh_attempt"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

TABLE = "beer_styles"
COLUMNS = ("ibu_min", "ibu_max")
PRECISION, SCALE = 6, 2


def _column_type(insp, column: str):
    """The reflected type of ``beer_styles.column``, or ``None`` if it is not there."""
    if not insp.has_table(TABLE):
        return None
    for col in insp.get_columns(TABLE):
        if col["name"] == column:
            return col["type"]
    return None


def _is_integer(column_type) -> bool:
    return isinstance(column_type, sa.Integer)


def _is_numeric(column_type) -> bool:
    # ``Float`` is a subclass of ``Numeric`` in SQLAlchemy, so say so twice.
    return isinstance(column_type, sa.Numeric) and not isinstance(column_type, sa.Float)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    insp = sa.inspect(bind)

    pending = [c for c in COLUMNS if _is_integer(_column_type(insp, c))]
    if not pending:
        return

    limit = 10 ** (PRECISION - SCALE)
    problems = []
    for column in pending:
        count = bind.execute(
            sa.text(
                'SELECT count(*) FROM "{t}" WHERE abs("{c}") >= {limit}'.format(  # nosec B608 # table and column are module constants
                    t=TABLE, c=column, limit=limit
                )
            )
        ).scalar()
        if count:
            problems.append(
                "%s.%s: %d value(s) do not fit NUMERIC(%d, %d)"
                % (TABLE, column, count, PRECISION, SCALE)
            )
    if problems:
        raise RuntimeError(
            "0085_style_ibu_numeric changed nothing, because it would have had to "
            "change an IBU to go on. Correct or clear these values and run the "
            "upgrade again: " + "; ".join(problems)
        )

    op.execute(
        'ALTER TABLE "{t}" '.format(t=TABLE)
        + ", ".join(
            'ALTER COLUMN "{c}" TYPE numeric({p}, {s}) USING "{c}"::numeric'.format(
                c=column, p=PRECISION, s=SCALE
            )
            for column in pending
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    insp = sa.inspect(bind)

    pending = [c for c in COLUMNS if _is_numeric(_column_type(insp, c))]
    if not pending:
        return

    for column in pending:
        rounded = bind.execute(
            sa.text(
                'SELECT count(*) FROM "{t}" WHERE "{c}" <> trunc("{c}")'.format(  # nosec B608 # table and column are module constants
                    t=TABLE, c=column
                )
            )
        ).scalar()
        if rounded:
            log.info(
                "0085 downgrade: rounding %d %s.%s value(s) to a whole number",
                rounded,
                TABLE,
                column,
            )

    op.execute(
        'ALTER TABLE "{t}" '.format(t=TABLE)
        + ", ".join(
            'ALTER COLUMN "{c}" TYPE integer USING round("{c}")::integer'.format(c=column)
            for column in pending
        )
    )
