"""Allow supplier products to have multiple variants per URL.

Maroma (and other suppliers) often uses a single product page URL with multiple
package-size variants. We therefore cannot enforce uniqueness on
(supplier_id, product_url) for all rows.

New uniqueness rules:
- If `external_product_id` is present: unique (supplier_id, external_product_id)
- If `external_product_id` is NULL: unique (supplier_id, product_url)

Revision ID: 0027_variant_uniqs
Revises: 0026_dedupe_supplier_products
Create Date: 2025-12-22
"""

from alembic import op
import sqlalchemy as sa


revision = "0027_variant_uniqs"
down_revision = "0026_dedupe_supplier_products"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Drop the old global constraint (blocks variants that share a URL).
    op.drop_constraint(
        "uq_supplier_products_supplier_id_product_url",
        "supplier_products",
        type_="unique",
    )

    # Enforce uniqueness by external_product_id when available.
    op.create_index(
        "uq_sp_sid_extid",
        "supplier_products",
        ["supplier_id", "external_product_id"],
        unique=True,
        postgresql_where=sa.text("external_product_id IS NOT NULL"),
    )

    # Fallback uniqueness by URL when external ids are missing.
    op.create_index(
        "uq_sp_sid_url_noext",
        "supplier_products",
        ["supplier_id", "product_url"],
        unique=True,
        postgresql_where=sa.text("external_product_id IS NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_sp_sid_url_noext",
        table_name="supplier_products",
    )
    op.drop_index(
        "uq_sp_sid_extid",
        table_name="supplier_products",
    )

    op.create_unique_constraint(
        "uq_supplier_products_supplier_id_product_url",
        "supplier_products",
        ["supplier_id", "product_url"],
    )
