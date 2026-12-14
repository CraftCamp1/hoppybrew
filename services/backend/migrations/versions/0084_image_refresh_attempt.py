"""When "Load Images" last tried each supplier product (#536).

One nullable ``timestamptz`` column on ``supplier_products``:
``image_refresh_attempted_at``.

``POST /supplier-products/refresh-missing-images`` backfills the catalog's
missing images ``limit`` products at a time, and the button says "click again
to continue". It used to take the first ``limit`` image-less products by id
every time, so once those were products whose page has no usable image (or
does not answer), every further click retried the same ones and the rest of
the catalog was never reached. Now every attempt is stamped here, whatever
came of it, and each call takes the products never tried first, then the ones
tried longest ago. Repeated clicks walk the whole list and then start over.

A column rather than a key in ``product_data``: that JSON is returned by the
API, overwritten by the scraper's upsert and searched as text by the catalog
search, so a timestamp in it would leak into all three.

``timestamptz``, like every timestamp column since ``0083``. **Nothing is
backfilled**: no product has been tried under this rule yet, and NULL sorts
first, which is what a product never tried should do.

Safe to re-run: a column that is already there is not added again. ``ADD
COLUMN ... NULL`` with no default, which PostgreSQL does without rewriting the
table, under a lock held for milliseconds.

The downgrade drops the column. What it held is only a scheduling hint (the
previous release has no use for it), so nothing of the brewer's is lost; it
still logs how many products had been tried.

Revision ID: 0084_image_refresh_attempt
Revises: 0083_timestamps_utc
Create Date: 2026-12-10
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0084_image_refresh_attempt"
down_revision = "0083_timestamps_utc"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

TABLE = "supplier_products"
COLUMN = "image_refresh_attempted_at"


def _columns(insp) -> set:
    if not insp.has_table(TABLE):
        return set()
    return {column["name"] for column in insp.get_columns(TABLE)}


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table(TABLE):
        return
    if COLUMN not in _columns(insp):
        op.add_column(
            TABLE, sa.Column(COLUMN, sa.DateTime(timezone=True), nullable=True)
        )


def downgrade() -> None:
    bind = op.get_bind()
    if COLUMN not in _columns(sa.inspect(bind)):
        return

    tried = bind.execute(
        sa.text(f"SELECT count(*) FROM {TABLE} WHERE {COLUMN} IS NOT NULL")  # nosec B608 # module constants
    ).scalar()
    if tried:
        log.info(
            "0084 downgrade: dropping the image-refresh attempt time of %d "
            "product(s); the next refresh starts from the lowest id again",
            tried,
        )
    op.drop_column(TABLE, COLUMN)
