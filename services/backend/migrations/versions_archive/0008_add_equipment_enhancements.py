"""add equipment efficiency and batch association

Revision ID: 0008_add_equipment_enhancements
Revises: 0007_add_inventory_tracking
Create Date: 2025-11-09 12:00:00.000000

"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


# revision identifiers, used by Alembic.
revision = "0008_add_equipment_enhancements"
down_revision = "0007_add_inventory_tracking"
branch_labels = None
depends_on = None


def has_column(bind, table_name: str, column_name: str) -> bool:
    """Check if a table has a specific column."""
    inspector = inspect(bind)
    try:
        columns = inspector.get_columns(table_name)
        return any(col['name'] == column_name for col in columns)
    except Exception:
        return False


def upgrade():
    bind = op.get_bind()
    
    # Add efficiency tracking fields to equipment table (if not exists)
    if 'equipment' in inspect(bind).get_table_names():
        if not has_column(bind, 'equipment', 'brewhouse_efficiency'):
            op.add_column(
                "equipment", sa.Column("brewhouse_efficiency", sa.Float(), nullable=True)
            )
        if not has_column(bind, 'equipment', 'mash_efficiency'):
            op.add_column("equipment", sa.Column("mash_efficiency", sa.Float(), nullable=True))

    # Add equipment_id foreign key to batches table (if not exists)
    if 'batches' in inspect(bind).get_table_names():
        if not has_column(bind, 'batches', 'equipment_id'):
            # For SQLite, use batch mode; for others, use regular alter
            with op.batch_alter_table("batches", schema=None) as batch_op:
                batch_op.add_column(sa.Column("equipment_id", sa.Integer(), nullable=True))
                batch_op.create_foreign_key(
                    "fk_batches_equipment_id",
                    "equipment",
                    ["equipment_id"],
                    ["id"],
                )
                batch_op.create_index(
                    "ix_batches_equipment_id",
                    ["equipment_id"],
                )


def downgrade():
    # Remove equipment_id from batches
    op.drop_index("ix_batches_equipment_id", table_name="batches")
    op.drop_constraint("fk_batches_equipment_id", "batches", type_="foreignkey")
    op.drop_column("batches", "equipment_id")

    # Remove efficiency fields from equipment
    op.drop_column("equipment", "mash_efficiency")
    op.drop_column("equipment", "brewhouse_efficiency")
