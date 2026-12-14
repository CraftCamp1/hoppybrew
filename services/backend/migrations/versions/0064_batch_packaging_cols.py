"""batches: the 14 packaging columns, and their three CHECKs (#399).

Everything a packaging record needs lived inside
``brewfather_data`` until now -- the date as epoch milliseconds, the method as
Brewfather's own words, the rest as a thin scattering of ``measured*`` keys --
and nothing could query, sort or validate any of it. These are columns rather
than more JSON because each one carries a unit, and a unit inside a JSON blob
is a unit nobody can check: ``carbonation.force`` is 26 rows of a bare number
whose unit took a reverse-engineered calculation to establish as psi.

The 14, all ``nullable=True``:

- ``packaging_date`` (DATE), ``ready_to_drink_date`` (DATE)
- ``package_type``, ``carbonation_method``, ``priming_sugar_type`` (VARCHAR(16),
  each with a CHECK, below)
- ``packaged_volume_l``, ``measured_og``, ``measured_fg``, ``measured_abv``,
  ``target_co2_volumes``, ``priming_sugar_g``, ``priming_temp_c``,
  ``carb_pressure_psi``, ``carb_temp_c`` (FLOAT)

Five of the last seven are NULL whichever carbonation method was used. That is
the cost of modelling a tagged union as columns, and at 34 rows it is cheaper
than a child table nobody needs: 26 live rows are ``Keg (Force)``, 7 are
``Sugar``, and **0 are both**.

The resulting volumes of CO2 are deliberately **not** a column. They are
derived on read by ``Batches.co2_volumes`` from the inputs stored here, because
a stored carbonation figure is free to drift away from the inputs that justify
it -- which is exactly what #397 and #398 were.

**On live this touches 0 rows.** 34 batches, 14 ``ADD COLUMN ... NULL``
statements, metadata-only; the data arrives in ``0065``. Guarded per column and
per constraint, so a re-run or a partially applied migration is a no-op.

Why the three CHECKs are PostgreSQL-only
----------------------------------------
``ck_batches_package_type``, ``ck_batches_carbonation_method`` and
``ck_batches_priming_sugar_type`` are created only on PostgreSQL, on the
``0049_supplier_prod_uniqs`` precedent. Adding a CHECK to an existing table on
SQLite needs ``op.batch_alter_table``, which recreates the table from
*reflected* metadata -- and SQLAlchemy's SQLite reflection does not return
CHECK constraints, so the recreation would silently drop ``ck_batches_status``
that ``0046`` added. Losing a constraint in order to add one is not a trade
worth making for a path that does not need it: SQLite never runs migrations
here (``modules.schema_manager`` uses ``create_all`` on SQLite), and the
``batches`` model declares all four CHECKs, so a SQLite database gets them from
the same single definition this file reads.

Each CHECK is written ``col IS NULL OR col IN (...)`` by
``Database.enums.nullable_in_list``, the same helper the model uses, so the two
cannot render different SQL.

Revision ID: 0064_batch_packaging_cols
Revises: 0063_devices_forward_state
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op

from Database.enums import (
    CARBONATION_METHODS,
    PACKAGE_TYPES,
    PRIMING_SUGAR_TYPES,
    nullable_in_list,
)


# revision identifiers, used by Alembic.
revision = "0064_batch_packaging_cols"
down_revision = "0063_devices_forward_state"
branch_labels = None
depends_on = None

TABLE = "batches"

COLUMNS = (
    ("packaging_date", sa.Date()),
    ("package_type", sa.String(length=16)),
    ("packaged_volume_l", sa.Float()),
    ("measured_og", sa.Float()),
    ("measured_fg", sa.Float()),
    ("measured_abv", sa.Float()),
    ("carbonation_method", sa.String(length=16)),
    ("target_co2_volumes", sa.Float()),
    ("priming_sugar_type", sa.String(length=16)),
    ("priming_sugar_g", sa.Float()),
    ("priming_temp_c", sa.Float()),
    ("carb_pressure_psi", sa.Float()),
    ("carb_temp_c", sa.Float()),
    ("ready_to_drink_date", sa.Date()),
)

# (constraint_name, column, allowed values)
CHECKS = (
    ("ck_batches_package_type", "package_type", PACKAGE_TYPES),
    ("ck_batches_carbonation_method", "carbonation_method", CARBONATION_METHODS),
    ("ck_batches_priming_sugar_type", "priming_sugar_type", PRIMING_SUGAR_TYPES),
)


def _existing_columns(bind) -> set:
    inspector = sa.inspect(bind)
    if not inspector.has_table(TABLE):
        return set()
    return {col["name"] for col in inspector.get_columns(TABLE)}


def _existing_checks(bind) -> set:
    """Names of the CHECK constraints already on ``batches``.

    PostgreSQL-only, which is all this is used for. ``get_check_constraints``
    returns the unnamed NOT NULL-style checks too on some dialects, so the
    guard matches on name and nothing else.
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

    # After the columns, never before: a CHECK naming a column that does not
    # exist yet is a syntax error, not a no-op.
    existing_checks = _existing_checks(bind)
    for constraint_name, column, values in CHECKS:
        if constraint_name in existing_checks:
            continue
        op.create_check_constraint(
            constraint_name, TABLE, nullable_in_list(column, values)
        )


def downgrade() -> None:
    """Drop the three CHECKs, then the 14 columns.

    This is the step that returns live to its pre-release shape. ``0065`` never
    touches ``brewfather_data``, so once these columns are gone the database
    holds exactly what it held before release 8 -- every value ``0065`` wrote
    was a copy of something that is still sitting in the JSON blob.

    It also means a downgrade **discards any packaging record entered through
    the form**, which is a real loss once T7b2 ships a sheet for it. Before
    then there is no way for such a record to exist.
    """
    bind = op.get_bind()

    if bind.dialect.name == "postgresql":
        existing_checks = _existing_checks(bind)
        for constraint_name, _column, _values in reversed(CHECKS):
            if constraint_name not in existing_checks:
                continue
            op.drop_constraint(constraint_name, TABLE, type_="check")

    present = _existing_columns(bind)
    for name, _type in reversed(COLUMNS):
        if name not in present:
            continue
        op.drop_column(TABLE, name)
