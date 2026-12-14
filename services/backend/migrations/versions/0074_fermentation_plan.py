"""batches.fermentation_started_at + fermentation_readings.pressure_bar.

Fermentation plan vs actual (batch 34, 7 Dec 2026). The fermentation page had a
profile on paper and readings on a chart, and nothing tying the two together in
time: a profile says "4 days at 18 C, then 2 at 20 C", and without knowing when
the yeast went in nobody -- page or brewer -- can say which of those is *now*.

Two nullable columns, nothing else touched:

* ``batches.fermentation_started_at`` (timestamptz): when the yeast was
  pitched. The anchor the plan's dates are counted from. The validated status
  transition sets it when a batch enters ``fermenting`` with it empty, and the
  brewer can correct it afterwards: batch 34 was moved to fermenting at 09:38 UTC
  and pitched at about 17:45 UTC, because the yeast had to be bought first.
* ``fermentation_readings.pressure_bar`` (float): a pressure read off a
  spunding valve's gauge. Bar, because the gauges on the FermZillas read bar;
  the profile's targets stay in psi (``fermentation_steps.pressure_psi``) and
  the API and UI show both.

Backfill: every batch that has a ``batch_workflow_history`` row moving it *to*
``fermenting`` gets the latest such ``changed_at`` as its anchor. Those
timestamps are naive and written by ``datetime.now()`` in a container that runs
on UTC, so they are read as UTC. Batches without such a row (most of live's
imported Brewfather batches) are left NULL, which the plan reads as "not
started" rather than inventing a date. Batches that already have a value are
never overwritten, so a re-run is a no-op.

Rollback: both are ``ADD COLUMN NULL``, so an older image simply does not read
them. ``downgrade`` drops both; the backfilled anchors can be recomputed from
the history rows they came from, and manual pressure readings are the only
data lost.

Revision ID: 0074_fermentation_plan
Revises: 0073_notifications
Create Date: 2026-12-07
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0074_fermentation_plan"
down_revision = "0073_notifications"
branch_labels = None
depends_on = None

COLUMNS = (
    ("batches", "fermentation_started_at", sa.DateTime(timezone=True)),
    ("fermentation_readings", "pressure_bar", sa.Float()),
)


def _columns(bind, table: str) -> set:
    inspector = sa.inspect(bind)
    if not inspector.has_table(table):
        return set()
    return {col["name"] for col in inspector.get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    for table, name, type_ in COLUMNS:
        if name in _columns(bind, table):
            continue
        op.add_column(table, sa.Column(name, type_, nullable=True))

    if sa.inspect(bind).has_table("batch_workflow_history"):
        bind.execute(
            sa.text(
                """
                UPDATE batches AS b
                   SET fermentation_started_at = h.started AT TIME ZONE 'UTC'
                  FROM (
                        SELECT batch_id, max(changed_at) AS started
                          FROM batch_workflow_history
                         WHERE to_status = 'fermenting'
                         GROUP BY batch_id
                       ) AS h
                 WHERE h.batch_id = b.id
                   AND b.fermentation_started_at IS NULL
                """
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    for table, name, _type in reversed(COLUMNS):
        if name in _columns(bind, table):
            op.drop_column(table, name)
