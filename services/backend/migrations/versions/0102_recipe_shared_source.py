"""Where a recipe copied from the Shared Recipes page came from.

``recipes.shared_source`` is new: JSON, nullable, NULL for every recipe that
was not copied from there. It holds the credit the recipe's licence asks for
(name, author, licence, link), and what the published recipe says that
``recipes`` has no column for: its description, tags, mash steps and water::

    {"slug": ..., "name": ..., "author": ..., "licence": "CC-BY-4.0",
     "url": ..., "copied_on": "2026-12-22", "fingerprint": ..., ...}

A column of its own, not the ``brewer`` or ``notes`` a recipe already has:
both are the brewer's to edit, and a credit that goes away with an edit is
not a credit. ``origin_recipe_id`` is not it either: it says which recipe of
this install a brewed snapshot was copied from. One JSON column rather than
six: it is written once, read as a whole with the recipe and never searched.

Additive, with no backfill: no recipe has been copied from there yet.

Safe to re-run: a column that is there already is left alone. The downgrade
drops it, and logs first how many recipes lose their credit; ``brewer`` keeps
the author's name.

If another revision is merged on top of ``0101_batch_kegs`` before this one,
only ``down_revision`` below changes: point it at that revision. The test for
this revision reads its parent from here.

Revision ID: 0102_recipe_shared_source
Revises: 0101_batch_kegs
Create Date: 2026-12-22
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0102_recipe_shared_source"
down_revision = "0101_batch_kegs"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

TABLE = "recipes"
COLUMN = "shared_source"


def _has_column(insp) -> bool:
    return insp.has_table(TABLE) and COLUMN in {
        column["name"] for column in insp.get_columns(TABLE)
    }


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if insp.has_table(TABLE) and not _has_column(insp):
        op.add_column(TABLE, sa.Column(COLUMN, sa.JSON(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    if not _has_column(sa.inspect(bind)):
        return
    credited = bind.execute(
        sa.text(
            f'SELECT count(*) FROM "{TABLE}" WHERE {COLUMN} IS NOT NULL'  # nosec B608
        )
    ).scalar()
    if credited:
        log.warning(
            "0102 downgrade: %d recipe(s) lose the link to the shared recipe "
            "they were copied from; the author stays in brewer",
            credited,
        )
    op.drop_column(TABLE, COLUMN)
