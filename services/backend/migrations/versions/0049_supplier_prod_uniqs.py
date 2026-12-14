"""Adopt the supplier-product uniqueness rules (#384, design finding F3).

These two partial unique indexes are the scraper's dedupe guarantee. They
existed only in the pre-#219 chain (revision 0027), which live was never on, so
the guarantee has never actually applied to live's 249 products.

A supplier like Maroma puts several package-size variants behind a single
product page URL, so uniqueness cannot be ``(supplier_id, product_url)`` for
every row. The rules are therefore split:

* ``external_product_id`` present -> unique ``(supplier_id, external_product_id)``
* ``external_product_id`` NULL    -> unique ``(supplier_id, product_url)``

Two partial unique indexes with complementary WHERE clauses, so exactly one rule
applies to any given row. Declared in ``SupplierProduct.__table_args__`` with
``postgresql_where``.

Measured on a copy of live before shipping: **0 violations of either rule**. All
249 rows have ``external_product_id IS NULL``, so ``uq_sp_sid_extid`` starts out
covering nothing and ``uq_sp_sid_url_noext`` has 0 duplicate
``(supplier_id, product_url)`` groups. Index creation only; 0 rows change.

PostgreSQL only: partial indexes are expressed through ``postgresql_where``, and
the SQLite test harness does not depend on the rule.

Revision ID: 0049_supplier_prod_uniqs
Revises: 0048_batch_equip_set_null
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0049_supplier_prod_uniqs"
down_revision = "0048_batch_equip_set_null"
branch_labels = None
depends_on = None

TABLE = "supplier_products"

# (index_name, [columns], where_clause)
_PARTIAL_UNIQUES = [
    ("uq_sp_sid_extid", ["supplier_id", "external_product_id"],
     "external_product_id IS NOT NULL"),
    ("uq_sp_sid_url_noext", ["supplier_id", "product_url"],
     "external_product_id IS NULL"),
]


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    existing = {index["name"] for index in sa.inspect(bind).get_indexes(TABLE)}
    for name, columns, where in _PARTIAL_UNIQUES:
        if name in existing:
            continue
        op.create_index(
            name,
            TABLE,
            columns,
            unique=True,
            postgresql_where=sa.text(where),
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    existing = {index["name"] for index in sa.inspect(bind).get_indexes(TABLE)}
    for name, _columns, _where in reversed(_PARTIAL_UNIQUES):
        if name in existing:
            op.drop_index(name, table_name=TABLE)
