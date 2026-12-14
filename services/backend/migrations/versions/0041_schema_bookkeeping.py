"""Schema bookkeeping after the baseline (#219).

Two statements, both instant, neither touching application data.

1. Widen ``alembic_version.version_num`` from Alembic's default VARCHAR(32) to
   VARCHAR(64). #296 already lost a revision to that 32-character ceiling
   ("value too long for type character varying(32)"), and the SQLite test suite
   cannot see the limit because SQLite ignores VARCHAR length. Note that this
   alters the PRIMARY KEY column of the table Alembic writes this revision's own
   id to, in the same transaction - proven to survive that, on a fresh database
   and on a restored copy of live (design note section 1.4.1).

2. Re-create ``ck_transaction_type`` on ``stock_transactions`` from the model
   definition. Live's constraint was built by an older SQLAlchemy and renders as
   ``ANY (ARRAY[(lit::varchar)::text, ...])``; the models render
   ``ANY ((ARRAY[lit::varchar, ...])::text[])``. Both accept exactly the same 11
   values and reject everything else (verified by INSERT on both shapes, design
   note section 2.3), so this is a rendering normalisation and not a behaviour
   change. It exists so that a pg_dump-level comparison of live against a fresh
   install returns nothing at all.

Revision ID: 0041_schema_bookkeeping
Revises: 0040_baseline
Create Date: 2026-10-20
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "0041_schema_bookkeeping"
down_revision = "0040_baseline"
branch_labels = None
depends_on = None


# Kept character-for-character in step with the CheckConstraint in
# Database/Models/stock_ledger.py so that re-creating it here is a no-op on a
# database the baseline just built. A migration is a snapshot, so the text is
# inlined rather than imported from the model.
CK_TRANSACTION_TYPE = (
    "transaction_type IN ('purchase', 'use', 'sample', 'waste', "
    "'adjust_up', 'adjust_down', 'transfer_in', 'transfer_out', "
    "'return', 'gift_in', 'gift_out')"
)


def upgrade() -> None:
    # PostgreSQL only. SQLite has no ALTER COLUMN TYPE and ignores VARCHAR
    # length, and it cannot drop a CHECK constraint without rebuilding the
    # table - there is nothing to normalise there either, because the only
    # rendering that exists on SQLite is the one the models produced.
    if op.get_bind().dialect.name != "postgresql":
        return

    op.alter_column(
        "alembic_version",
        "version_num",
        existing_type=sa.String(32),
        type_=sa.String(64),
        existing_nullable=False,
    )

    op.drop_constraint("ck_transaction_type", "stock_transactions", type_="check")
    op.create_check_constraint(
        "ck_transaction_type", "stock_transactions", CK_TRANSACTION_TYPE
    )


def downgrade() -> None:
    # Deliberately one-way. Narrowing version_num back to VARCHAR(32) would
    # truncate - or fail on - the id of any revision that uses the extra room,
    # including whichever revision is current at the time, so there is no safe
    # automatic reversal. The CHECK constraint's old rendering carried no
    # information the new one lacks, so there is nothing to restore.
    pass
