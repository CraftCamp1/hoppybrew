"""The Tasting Journal: drinks that are not a batch, with photos.

An entry is a row in ``tastings`` without a ``batch_id``. This adds what such a
drink needs, all nullable, so nothing about a batch's tastings changes:

* ``client_id``: a UUID made on the phone, unique, so an upload that arrives
  twice is one entry;
* ``beverage_type``, ``drink_name``, ``brewery``, ``style``, ``abv``, ``ibu``,
  ``hops``, ``place``, ``trip``, ``drink_again``.

And one table, ``tasting_photos``: the kind of photo and where its file is
under ``UPLOAD_DIR``. The files themselves are not in the database.

No backfill: nothing wrote a tasting without a batch before this.

Safe to re-run: a column, constraint or table that is there is left alone.

**The downgrade** drops the table and the columns, and deletes the journal's
entries, which the version before cannot show or delete; it logs how many. The
photo files stay under ``UPLOAD_DIR/journal`` and can be deleted by hand.

If another revision is merged on top of ``0105_tastings`` before this one, only
``down_revision`` below changes: point it at that revision. The test for this
revision reads its parent from here.

Revision ID: 0106_tasting_journal
Revises: 0105_tastings
Create Date: 2026-12-23
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0106_tasting_journal"
down_revision = "0105_tastings"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

COLUMNS = (
    ("client_id", sa.String(36)),
    ("beverage_type", sa.String(16)),
    ("drink_name", sa.String(200)),
    ("brewery", sa.String(200)),
    ("style", sa.String(120)),
    ("abv", sa.Float()),
    ("ibu", sa.Float()),
    ("hops", sa.String(500)),
    ("place", sa.String(200)),
    ("trip", sa.String(120)),
    ("drink_again", sa.String(8)),
)
CHECKS = (
    ("ck_tastings_beverage_type", "beverage_type IS NULL OR beverage_type IN ('beer', 'cider')"),
    ("ck_tastings_drink_again", "drink_again IS NULL OR drink_again IN ('yes', 'maybe', 'no')"),
    ("ck_tastings_abv", "abv IS NULL OR (abv >= 0 AND abv <= 100)"),
    ("ck_tastings_ibu", "ibu IS NULL OR (ibu >= 0 AND ibu <= 1000)"),
)
UNIQUE = "uq_tastings_client_id"


def _columns(insp) -> set:
    return {column["name"] for column in insp.get_columns("tastings")}


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    there = _columns(insp)
    for name, kind in COLUMNS:
        if name not in there:
            op.add_column("tastings", sa.Column(name, kind, nullable=True))
    checks = {check["name"] for check in insp.get_check_constraints("tastings")}
    for name, condition in CHECKS:
        if name not in checks:
            op.create_check_constraint(name, "tastings", condition)
    if UNIQUE not in {unique["name"] for unique in insp.get_unique_constraints("tastings")}:
        op.create_unique_constraint(UNIQUE, "tastings", ["client_id"])
    if not insp.has_table("tasting_photos"):
        op.create_table(
            "tasting_photos",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "tasting_id", sa.Integer(),
                sa.ForeignKey("tastings.id", ondelete="CASCADE"), nullable=False,
            ),
            sa.Column("client_id", sa.String(36), nullable=False),
            sa.Column("kind", sa.String(16), nullable=False),
            sa.Column("file", sa.String(200), nullable=False),
            sa.Column("width", sa.Integer(), nullable=False),
            sa.Column("height", sa.Integer(), nullable=False),
            sa.Column("size_bytes", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("client_id", name="uq_tasting_photos_client_id"),
            sa.UniqueConstraint("file", name="uq_tasting_photos_file"),
            sa.CheckConstraint(
                "kind IS NULL OR kind IN ('bottle', 'label', 'tap_list', 'other')",
                name="ck_tasting_photos_kind",
            ),
        )
        op.create_index("ix_tasting_photos_tasting_id", "tasting_photos", ["tasting_id"])


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    photos = 0
    if insp.has_table("tasting_photos"):
        photos = bind.execute(sa.text("SELECT count(*) FROM tasting_photos")).scalar()
        op.drop_table("tasting_photos")
    there = _columns(insp)
    if "client_id" not in there:
        return
    entries = bind.execute(sa.text("DELETE FROM tastings WHERE batch_id IS NULL")).rowcount
    if entries or photos:
        log.warning(
            "0106 downgrade: %d journal entries are deleted; the files of %d "
            "photo(s) stay under UPLOAD_DIR/journal", entries, photos,
        )
    for name, _kind in reversed(COLUMNS):
        if name in there:
            # PostgreSQL drops the column's CHECK and UNIQUE with it.
            op.drop_column("tastings", name)
