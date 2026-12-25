"""Where a recipe was made from, and what a shop charges for a parcel.

Two nullable columns, both empty after the upgrade:

- ``recipes.made_from_recipe_id``: for a recipe saved with "Make it mine", the
  recipe it was made from. Deleting the original leaves the version without
  the link.
- ``scraping_suppliers.delivery``: the shop's delivery prices as somebody typed
  them in, in the shop's currency (``Database.Schemas.delivery``).

Safe to re-run: a column that is there already is not added again. The
downgrade drops both, and logs first how many rows held something.

If another revision is merged on top of ``0107_ai_photo_consents`` before this
one, only ``down_revision`` below changes: point it at that revision. The test
for this revision reads its parent from here.

Revision ID: 0108_make_it_mine
Revises: 0107_ai_photo_consents
Create Date: 2026-12-25
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0108_make_it_mine"
down_revision = "0107_ai_photo_consents"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

INDEX = "ix_recipes_made_from_recipe_id"
CONSTRAINT = "recipes_made_from_recipe_id_fkey"


def _columns(table: str) -> set:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table(table):
        return set()
    return {column["name"] for column in insp.get_columns(table)}


def upgrade() -> None:
    recipes = _columns("recipes")
    if recipes and "made_from_recipe_id" not in recipes:
        with op.batch_alter_table("recipes") as batch:
            batch.add_column(sa.Column("made_from_recipe_id", sa.Integer(), nullable=True))
            batch.create_foreign_key(
                CONSTRAINT, "recipes", ["made_from_recipe_id"], ["id"], ondelete="SET NULL"
            )
            batch.create_index(INDEX, ["made_from_recipe_id"])
    shops = _columns("scraping_suppliers")
    if shops and "delivery" not in shops:
        op.add_column("scraping_suppliers", sa.Column("delivery", sa.JSON(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    if "delivery" in _columns("scraping_suppliers"):
        held = bind.execute(
            sa.text("SELECT count(*) FROM scraping_suppliers WHERE delivery IS NOT NULL")
        ).scalar()
        log.info("0108 downgrade: the delivery prices of %s shops go", held)
        op.drop_column("scraping_suppliers", "delivery")
    if "made_from_recipe_id" in _columns("recipes"):
        held = bind.execute(
            sa.text("SELECT count(*) FROM recipes WHERE made_from_recipe_id IS NOT NULL")
        ).scalar()
        log.info("0108 downgrade: %s recipes lose the link to their original", held)
        with op.batch_alter_table("recipes") as batch:
            batch.drop_index(INDEX)
            batch.drop_constraint(CONSTRAINT, type_="foreignkey")
            batch.drop_column("made_from_recipe_id")
