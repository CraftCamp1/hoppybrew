"""fermentation_readings clock columns become timestamptz.

``timestamp`` and ``created_at`` were ``timestamp without time zone``. A device
posts from the LAN with no timestamp of its own, so the server stamps the
reading -- and a naive column records that stamp with no statement of which
clock it came from. Two readings an hour apart across a DST change then sort
wrongly, and a reading exported and re-imported shifts.

**How existing naive values are read: as UTC, explicitly.** The conversion says
``USING col AT TIME ZONE 'UTC'`` rather than letting PostgreSQL apply the
session's ``TimeZone``, which would give a different answer on a differently
configured server and make this migration's result depend on where it ran. UTC
is the right reading because the only writer so far is the manual endpoint via
``datetime.now`` on a container whose TZ is UTC.

**On live this touches 0 rows**: ``fermentation_readings`` is empty (measured on
the 2026-10-21 04:20 dump, 0 rows, both columns naive). The explicit cast
matters anyway, for a dev database and for any future import.

``created_at`` is converted alongside ``timestamp``, which the task names on its
own: both are naive, both are returned by the API, and converting half of a
table's clock columns is drift with extra steps.

The downgrade is exact: ``USING col AT TIME ZONE 'UTC'`` back to naive returns
the same wall-clock values it started from.

**Why each step is guarded on the column's current type (added with ``0062``).**
``AT TIME ZONE 'UTC'`` is not idempotent, because it means two different things
depending on what it is applied to. On a naive column it *attaches* UTC, which
is what this migration wants. On a column that is already ``timestamptz`` it
*strips* the zone, yielding a naive timestamp in UTC -- which the surrounding
``TYPE timestamptz`` cast then re-reads through the session's ``TimeZone``. So a
second run on a server whose ``TimeZone`` is ``Europe/Oslo`` would silently move
every reading two hours. The guard reads the column's type and returns when
there is nothing to do, in both directions.

Editing a revision that has already been applied is safe here, and is the
narrowest fix available: live is at ``0061``, so Alembic will never run ``0052``
there again, and the guard can only change what happens on a fresh database or
in a test. The alternative -- a new revision that undoes a bad re-run -- would
only help after the damage.

Revision ID: 0052_readings_timestamptz
Revises: 0051_drop_user_password
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0052_readings_timestamptz"
down_revision = "0051_drop_user_password"
branch_labels = None
depends_on = None

TABLE = "fermentation_readings"
COLUMNS = ("timestamp", "created_at")

AWARE = "timestamp with time zone"
NAIVE = "timestamp without time zone"


def _is_postgresql(bind) -> bool:
    return bind.dialect.name == "postgresql"


def _data_type(bind, column: str) -> str:
    """What PostgreSQL currently calls this column's type, or ``""``."""
    found = bind.execute(
        sa.text(
            "SELECT data_type FROM information_schema.columns "
            "WHERE table_name = :table AND column_name = :column"
        ),
        {"table": TABLE, "column": column},
    ).scalar()
    return found or ""


def upgrade() -> None:
    bind = op.get_bind()
    if not _is_postgresql(bind):
        # SQLite has no distinct timestamptz type -- DateTime(timezone=True)
        # and DateTime render the same column there -- so there is nothing to
        # alter and nothing to get wrong.
        return
    for column in COLUMNS:
        if _data_type(bind, column) != NAIVE:
            # Already aware (or the column is gone). Re-applying the cast here
            # would strip the zone and re-read the value through the session's
            # TimeZone, moving every row. See the module docstring.
            continue
        op.execute(
            f'ALTER TABLE {TABLE} ALTER COLUMN "{column}" '
            f'TYPE timestamptz USING "{column}" AT TIME ZONE \'UTC\''
        )


def downgrade() -> None:
    bind = op.get_bind()
    if not _is_postgresql(bind):
        return
    for column in COLUMNS:
        if _data_type(bind, column) != AWARE:
            continue
        op.execute(
            f'ALTER TABLE {TABLE} ALTER COLUMN "{column}" '
            f'TYPE timestamp USING "{column}" AT TIME ZONE \'UTC\''
        )
