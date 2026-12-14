"""batches.equipment_id gets ON DELETE SET NULL (#223).

Equipment profiles are shared, reusable rows that batches reference one at a
time. Every other batch -> profile FK (mash, water, source_water, target_water,
fermentation) already uses ``ondelete="SET NULL"``, but ``batches.equipment_id``
was created without one, so on PostgreSQL deleting an equipment profile that any
batch references fails with an FK error. This rebuilds the constraint so
equipment behaves like its siblings.

A constraint rebuild, not a data change: 0 rows are touched. The new constraint
revalidates the existing ``equipment_id`` values, which already satisfy the same
FK, so it cannot fail on data that was valid a moment earlier.

Revision ID: 0048_batch_equip_set_null
Revises: 0047_profile_name_uniques
Create Date: 2026-10-21
"""

from alembic import op


# revision identifiers, used by Alembic.
revision = "0048_batch_equip_set_null"
down_revision = "0047_profile_name_uniques"
branch_labels = None
depends_on = None

FK_NAME = "batches_equipment_id_fkey"


def upgrade() -> None:
    # SQLite cannot ALTER a constraint in place; batch_alter_table recreates the
    # table. On PostgreSQL this issues DROP/ADD CONSTRAINT.
    with op.batch_alter_table("batches", schema=None) as batch_op:
        batch_op.drop_constraint(FK_NAME, type_="foreignkey")
        batch_op.create_foreign_key(
            FK_NAME,
            "equipment",
            ["equipment_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("batches", schema=None) as batch_op:
        batch_op.drop_constraint(FK_NAME, type_="foreignkey")
        batch_op.create_foreign_key(
            FK_NAME,
            "equipment",
            ["equipment_id"],
            ["id"],
        )
