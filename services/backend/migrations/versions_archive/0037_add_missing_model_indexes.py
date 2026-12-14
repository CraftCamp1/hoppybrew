"""Add model-declared indexes missing from the migration chain (issue #115).

These indexes are declared on the models (``index=True`` / FK indexes) and are
present in a create_all-built database, but no migration created them — so a
from-scratch ``alembic upgrade head`` build lacked them. Several back real query
filters (the stock_transactions columns are filtered by the /transactions
endpoint; recipes.style_id is an FK). Idempotent: skips any that already exist.
"""

from alembic import op
import sqlalchemy as sa


revision = "0037_add_missing_model_indexes"
down_revision = "0036_align_water_ion_types"
branch_labels = None
depends_on = None

# (index_name, table, [columns])
_INDEXES = [
    ("ix_batch_tasks_id", "batch_tasks", ["id"]),
    ("ix_cost_analysis_summary_id", "cost_analysis_summary", ["id"]),
    ("ix_recipe_versions_id", "recipe_versions", ["id"]),
    ("ix_recipes_style_id", "recipes", ["style_id"]),
    ("ix_stock_transactions_batch_id", "stock_transactions", ["batch_id"]),
    ("ix_stock_transactions_lot_number", "stock_transactions", ["lot_number"]),
    ("ix_stock_transactions_stock_item_id", "stock_transactions", ["stock_item_id"]),
    (
        "ix_stock_transactions_transaction_type",
        "stock_transactions",
        ["transaction_type"],
    ),
]


def _existing(insp, table):
    if not insp.has_table(table):
        return set()
    return {ix["name"] for ix in insp.get_indexes(table)}


def upgrade():
    insp = sa.inspect(op.get_bind())
    for name, table, cols in _INDEXES:
        if not insp.has_table(table):
            continue
        if name not in _existing(insp, table):
            op.create_index(name, table, cols, unique=False)


def downgrade():
    insp = sa.inspect(op.get_bind())
    for name, table, _cols in reversed(_INDEXES):
        if name in _existing(insp, table):
            op.drop_index(name, table_name=table)
