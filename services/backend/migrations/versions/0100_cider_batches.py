"""Cider batches: the process steps a batch records, and a stage on its fermentables.

What a cider batch needs that a beer batch did not (docs/beverage-types.md).

``batch_steps`` is new: one row for each process step a batch has recorded
as done::

    id              INTEGER      primary key
    batch_id        INTEGER      NOT NULL -> batches.id, ON DELETE CASCADE
    step_key        VARCHAR(32)  NOT NULL -- "treat_must", "pitch", ...
    done_at         TIMESTAMPTZ  NOT NULL -- when the step was done
    wait_hours      FLOAT        -- how long to wait after it, if at all
    volume_before_l FLOAT        -- the volume the step started from
    gravity_before  FLOAT
    gravity_after   FLOAT
    notes           TEXT
    task_id         INTEGER      -> batch_tasks.id, ON DELETE SET NULL
    created_at, updated_at       TIMESTAMPTZ NOT NULL

``task_id`` is the Brew Schedule task that says when the step's wait is over
(a day after the Campden, say); deleting that task leaves the step.

Deliberately absent:

- a CHECK on ``step_key``. Which steps a drink has is data in
  ``modules/beverage_types.py`` and the API holds a step to it; a constraint
  here would need a migration for every step added.
- a unique constraint on ``(batch_id, step_key)``. Today the API keeps one
  record per step, but back-sweetening can happen more than once and a later
  release records each time. The pair is indexed, not unique.

``inventory_fermentables`` (a batch's own copy of the recipe's rows) gains::

    stage VARCHAR NULL

which ``recipe_fermentables`` has had all along: when the row goes in
(``mash``, ``boil``, ``fermentation``). NULL on every existing row, which
means what it meant before the column existed: nothing said. No existing
value is read or written.

Safe to re-run: a table, index or column that is there already is left alone.

The downgrade drops the table and the column, and logs first how many step
records and staged rows that loses.

If another revision is merged on top of ``0099_cider_recipes`` before this
one, only ``down_revision`` below changes: point it at that revision. The
test for this revision reads its parent from here.

Revision ID: 0100_cider_batches
Revises: 0099_cider_recipes
Create Date: 2026-12-21
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0100_cider_batches"
down_revision = "0099_cider_recipes"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

STEPS = "batch_steps"
STEP_INDEXES = (
    ("ix_batch_steps_id", ["id"]),
    ("ix_batch_steps_batch_id", ["batch_id"]),
    ("ix_batch_steps_batch_step", ["batch_id", "step_key"]),
)

FERMENTABLES = "inventory_fermentables"
STAGE = "stage"


def _columns(insp, table: str) -> set:
    if not insp.has_table(table):
        return set()
    return {column["name"] for column in insp.get_columns(table)}


def _indexes(insp, table: str) -> set:
    if not insp.has_table(table):
        return set()
    return {index["name"] for index in insp.get_indexes(table)}


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if not insp.has_table(STEPS):
        op.create_table(
            STEPS,
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("batch_id", sa.Integer(), nullable=False),
            sa.Column("step_key", sa.String(length=32), nullable=False),
            sa.Column("done_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("wait_hours", sa.Float(), nullable=True),
            sa.Column("volume_before_l", sa.Float(), nullable=True),
            sa.Column("gravity_before", sa.Float(), nullable=True),
            sa.Column("gravity_after", sa.Float(), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("task_id", sa.Integer(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["task_id"], ["batch_tasks.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
    # A fresh inspector, so it sees the table just made.
    have = _indexes(sa.inspect(bind), STEPS)
    for name, columns in STEP_INDEXES:
        if name not in have:
            op.create_index(name, STEPS, columns, unique=False)

    have = _columns(insp, FERMENTABLES)
    if have and STAGE not in have:
        op.add_column(FERMENTABLES, sa.Column(STAGE, sa.String(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if STAGE in _columns(insp, FERMENTABLES):
        staged = bind.execute(
            sa.text(
                f'SELECT count(*) FROM "{FERMENTABLES}" '  # nosec B608
                f'WHERE "{STAGE}" IS NOT NULL'
            )
        ).scalar()
        if staged:
            log.warning(
                "0100 downgrade: %d batch fermentable(s) say when they go in; "
                "they keep their row and lose the column that says so",
                staged,
            )
        with op.batch_alter_table(FERMENTABLES) as batch:
            batch.drop_column(STAGE)

    if insp.has_table(STEPS):
        recorded = bind.execute(
            sa.text(f'SELECT count(*) FROM "{STEPS}"')  # nosec B608
        ).scalar()
        if recorded:
            log.warning(
                "0100 downgrade: %d recorded batch step(s) are deleted with "
                "their table; the batches, their tasks and their timeline "
                "notes stay",
                recorded,
            )
        have = _indexes(insp, STEPS)
        for name, _ in reversed(STEP_INDEXES):
            if name in have:
                op.drop_index(name, table_name=STEPS)
        op.drop_table(STEPS)
