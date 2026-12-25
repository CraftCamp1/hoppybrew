"""The AI chat may suggest the profiles of a batch.

``ai_proposals`` gains ``batch_id``, the batch such a suggestion is for, and
its ``kind`` may now also be ``batch``. Nothing in an existing row changes.

Safe to re-run: a column that is there already is not added again, and the
CHECK is dropped and made anew.

The downgrade deletes the suggestions of this kind, because the older app
cannot show them; it logs how many. The batches keep the profiles that were
accepted.

If another revision is merged on top of ``0108_make_it_mine`` before this
one, only ``down_revision`` below changes: point it at that revision. The test
for this revision reads its parent from here.

Revision ID: 0109_ai_batch_profiles
Revises: 0108_make_it_mine
Create Date: 2026-12-25
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0109_ai_batch_profiles"
down_revision = "0108_make_it_mine"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

TABLE = "ai_proposals"
INDEX = "ix_ai_proposals_batch_id"
CONSTRAINT = "ai_proposals_batch_id_fkey"
CHECK = "ck_ai_proposals_kind"


def _columns() -> set:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table(TABLE):
        return set()
    return {column["name"] for column in insp.get_columns(TABLE)}


def _kinds(*kinds: str) -> None:
    names = {c["name"] for c in sa.inspect(op.get_bind()).get_check_constraints(TABLE)}
    with op.batch_alter_table(TABLE) as batch:
        if CHECK in names:
            batch.drop_constraint(CHECK, type_="check")
        batch.create_check_constraint(CHECK, f"kind IN ({', '.join(repr(k) for k in kinds)})")


def upgrade() -> None:
    columns = _columns()
    if not columns:
        return
    if "batch_id" not in columns:
        with op.batch_alter_table(TABLE) as batch:
            batch.add_column(sa.Column("batch_id", sa.Integer(), nullable=True))
            batch.create_foreign_key(
                CONSTRAINT, "batches", ["batch_id"], ["id"], ondelete="SET NULL"
            )
            batch.create_index(INDEX, ["batch_id"])
    _kinds("new", "change", "batch")


def downgrade() -> None:
    if "batch_id" not in _columns():
        return
    gone = op.get_bind().execute(sa.text("DELETE FROM ai_proposals WHERE kind = 'batch'")).rowcount
    log.info("0109 downgrade: %s suggestions for the profiles of a batch go", gone)
    _kinds("new", "change")
    with op.batch_alter_table(TABLE) as batch:
        batch.drop_index(INDEX)
        batch.drop_constraint(CONSTRAINT, type_="foreignkey")
        batch.drop_column("batch_id")
