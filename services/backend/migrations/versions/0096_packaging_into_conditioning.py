"""Packaging is the step into conditioning, not a phase (release 2.3.0).

The batch phases were planning, brewing, fermenting, conditioning, packaging,
complete, with conditioning as bulk conditioning *before* packaging. That is
not how most homebrewers work: a kegging brewer kegs and then conditions and
carbonates in the keg; a bottling brewer primes, bottles and bottle-conditions.
From 2.3.0 the phases are planning, brewing, fermenting, conditioning,
complete, and kegging or bottling is the move from fermenting into
conditioning (``POST /batches/{id}/package``).

This revision moves every batch that is still in ``packaging`` to
``conditioning``. Conditioning now starts on the packaging date, so a batch
with no conditioning start date gets its packaging date; a recorded start
date is kept. Nothing else is touched:

* the ``packaging`` value stays in ``ck_batches_status`` (``BatchStatus``
  keeps it for old rows and imports; no transition leads into it), so the
  schema does not change;
* ``batch_workflow_history`` rows into or out of ``packaging`` stay as they
  are: they are the record of what happened.

Safe to run on any install: both statements only match batches in
``packaging``, so a second run, or an install with none (the original live
install had none when this was written), changes nothing. The number of
batches moved is logged.

The downgrade does nothing. Which conditioning batches were in packaging
before the upgrade is not recorded anywhere, and moving every conditioning
batch with a packaging record back would also move the ones packaged through
the new flow. Release 2.2's code reads a conditioning batch with a packaging
record correctly; it only offers to package it again.

Revision ID: 0096_packaging_into_conditioning
Revises: 0095_starter_library
Create Date: 2026-12-21
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0096_packaging_into_conditioning"
down_revision = "0095_starter_library"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        sa.text(
            "UPDATE batches SET conditioning_start_date = packaging_date "
            "WHERE status = 'packaging' AND conditioning_start_date IS NULL"
        )
    )
    moved = bind.execute(
        sa.text(
            "UPDATE batches SET status = 'conditioning' WHERE status = 'packaging'"
        )
    ).rowcount
    log.info("Batches moved from packaging to conditioning: %s", moved)


def downgrade() -> None:
    # Deliberately nothing: see the module docstring.
    pass
