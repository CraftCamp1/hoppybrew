"""Enforce batches.status with a CHECK constraint (#227).

``batches.status`` was free text, so any bulk update, import or bug could
persist a value the workflow state machine does not recognise. This adds
``ck_batches_status``, whose allowed set is generated from the single
``BatchStatus`` enum definition, mirroring the ``ck_transaction_type`` pattern
on ``stock_transactions``.

Two guards run first, in this order:

1. Case and whitespace drift is absorbed, but **only on rows that need it**
   (``WHERE status <> lower(trim(status))``), so a database whose statuses are
   already clean is not rewritten. Live's 34 batches are already clean, so this
   updates 0 rows there.
2. If a non-null status still falls outside the enum, the migration fails
   loudly with the offending values rather than guessing what the user meant.
   NULL is not treated as invalid, because the constraint this creates accepts
   NULL as every SQL ``IN`` does; the model declares the column
   ``nullable=False`` anyway.

Revision ID: 0046_batches_status_check
Revises: 0045_fk_indexes
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op

from Database.enums import BatchStatus


# revision identifiers, used by Alembic.
revision = "0046_batches_status_check"
down_revision = "0045_fk_indexes"
branch_labels = None
depends_on = None

# SQL literal list, generated from the single enum definition so the constraint
# cannot drift from Python.
_VALID_IN_LIST = ", ".join("'{v}'".format(v=s.value) for s in BatchStatus)


def upgrade() -> None:
    bind = op.get_bind()

    bind.execute(
        sa.text(
            "UPDATE batches SET status = lower(trim(status)) "
            "WHERE status IS NOT NULL AND status <> lower(trim(status))"
        )
    )

    invalid = bind.execute(
        sa.text(
            "SELECT DISTINCT status FROM batches "  # nosec B608 # the IN list is built from the BatchStatus enum, not input
            "WHERE status IS NOT NULL AND status NOT IN ({valid})".format(
                valid=_VALID_IN_LIST
            )
        )
    ).fetchall()
    if invalid:
        bad = ", ".join(repr(row[0]) for row in invalid)
        raise RuntimeError(
            "Cannot add ck_batches_status: batches contains statuses outside "
            "BatchStatus ({bad}). Reconcile these rows before migrating.".format(
                bad=bad
            )
        )

    # Batch mode so SQLite recreates the table safely.
    with op.batch_alter_table("batches") as batch_op:
        batch_op.create_check_constraint(
            "ck_batches_status", "status IN ({valid})".format(valid=_VALID_IN_LIST)
        )


def downgrade() -> None:
    with op.batch_alter_table("batches") as batch_op:
        batch_op.drop_constraint("ck_batches_status", type_="check")
