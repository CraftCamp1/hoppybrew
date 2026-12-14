"""Every naive timestamp column becomes ``timestamptz`` (#318).

Before this revision the schema had 70 ``timestamp without time zone`` columns
and 35 ``timestamp with time zone`` ones (the inventory is the comment on
#318). A naive value goes to the browser without an offset and
``new Date("2026-12-08T17:46:22")`` reads it as *local* time, so every naive
UTC value was drawn one hour early in Central Europe in winter and two in summer,
while its aware neighbour (a fermentation reading, a timeline note) was drawn
right. After this revision every timestamp column is ``timestamptz``, the
models declare all of them as ``Database.timestamps.UTCDateTime`` and every
writer uses ``utc_now()``.

The key question: which zone were the naive values written in?
================================================================

Naive values have no zone; the cast has to supply one. Three clocks wrote
these columns, and the answer was established from live (read-only, 9 Dec
2026, at ``0082_brew_day_volumes``), not assumed:

1. **The database clock** (``DEFAULT now()`` / ``CURRENT_TIMESTAMP``, ORM
   ``onupdate=func.now()``) renders in the server's ``TimeZone``. Live:
   ``SHOW timezone`` = ``UTC``, source ``configuration file``
   (``postgresql.conf: timezone = UTC``); no per-database or per-role
   override (``pg_db_role_setting`` is empty).
2. **The app's Python clock** -- ``datetime.utcnow()`` is UTC by definition;
   ``datetime.now()`` is the *container's* local wall clock. Live container:
   ``date`` prints ``UTC``, ``TZ`` unset, ``/etc/localtime -> Etc/UTC``; no
   ``TZ`` in ``Dockerfile``, ``services/backend/Dockerfile``, either compose
   file or the deployed stack's compose file, and none in their git history.
3. **Request bodies and the Brewfather import.** The app's forms send
   ``toISOString()`` (UTC, millisecond precision) or a bare date; the
   importer used ``datetime.fromtimestamp`` (the container's clock, so UTC).

The container being UTC *today* does not prove it always was, so the rows
were compared where one request wrote both a database-clock column and a
Python-clock column. Local time was UTC+2 on both days; had the container run
in local time the Python values would be two hours ahead:

=====================  ==================================  ===============================  =========
written                database clock (``now()``)          Python ``datetime.now()``        delta
=====================  ==================================  ===============================  =========
2026-04-21 (import)    ``water.created_at``                ``batches.created_at``,          +4.9 s to
                       ``19:38:23.658817``                 32 batches, ``19:38:28``-``36``  +12.9 s
2026-06-09 (receive)   ``stock_transactions.created_at``   ``.transaction_date``            +11 ms
                       ``08:45:36.959664``                 ``08:45:36.970647``
2026-06-09 (receive)   ``wanted_items.updated_at``         ``wanted_items.received_at``     +11 ms
                       ``08:45:36.959664``                 ``08:45:36.970894``
=====================  ==================================  ===============================  =========

Request-body values agree too: ``batch_tasks.completed_at`` for task 12 is
``09:51:01.828`` (a ``toISOString()``, UTC) and the same row's
``updated_at`` (Python clock) is ``09:51:18`` -- 17 s later, not an hour.
``batches.brew_date`` holds 14 rows at ``22:00`` and 6 at ``23:00``: local
midnight in summer and winter, written as a UTC instant by the importer.
And no naive value on live is later than the present UTC time, which a
local-time writer would have produced on the day it wrote.

**Decision: every naive value on live is a UTC wall clock.** Each column is
converted with ``USING col AT TIME ZONE <zone>``, where the zone is chosen per
column by who wrote it:

- ``DB_CLOCK`` -- written *only* by the database clock: read in the server's
  own ``TimeZone`` (``current_setting('TimeZone')``). On live that is ``UTC``;
  on a development server configured in another zone it is still the zone
  the values were rendered in. ``0081`` read ``water.created_at`` the same
  way.
- ``APP_UTC`` -- everything else: Python ``utcnow()`` / ``now()`` in a UTC
  container, request bodies, the importer, and the columns where a database
  default and an explicit Python stamp are mixed. Read as ``'UTC'``,
  explicitly, so the result does not depend on the session.

The two groups are listed below with what wrote each column. A column that is
already aware, or absent, is skipped -- ``AT TIME ZONE`` applied to a
``timestamptz`` *strips* the zone and the cast re-reads it through the
session's ``TimeZone`` (see ``0052``), so the guard is what makes a second run
harmless.

What this does not do
=====================

- ``batches.brew_date`` stays a timestamp (now aware) rather than becoming a
  ``date``: it holds instants (``toISOString()`` saves) beside calendar days,
  and splitting it is a separate decision (#318 comment, step 5). Read as
  UTC every row keeps its instant: the importer's 22:00/23:00 rows become
  local midnight of the brew day, a bare date becomes 01:00/02:00 local the
  same day.
- ``inventory_yeasts.manufacture_date`` / ``expiry_date`` hold calendar dates
  in a timestamp; they become ``timestamptz`` like the rest (all NULL on
  live) and are not turned into ``date`` here.

Cost: each ``ALTER COLUMN TYPE`` rewrites its table under an ACCESS EXCLUSIVE
lock; one statement per table, so each table is rewritten once. The largest
table on live has 377 rows. No view depends on any of these columns.

The downgrade is exact: ``USING col AT TIME ZONE <same zone>`` turns each
aware value back into the wall clock it was read from.

Revision ID: 0083_timestamps_utc
Revises: 0082_brew_day_volumes
Create Date: 2026-12-09
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0083_timestamps_utc"
down_revision = "0082_brew_day_volumes"
branch_labels = None
depends_on = None

AWARE = "timestamp with time zone"
NAIVE = "timestamp without time zone"

# The zone a naive value is read in, by who wrote the column.
DB_CLOCK = "current_setting('TimeZone')"
APP_UTC = "'UTC'"

# table -> ((column, zone), ...). Writers as found on live and in the code
# before this release; "server" is DEFAULT now()/CURRENT_TIMESTAMP and ORM
# onupdate=func.now().
COLUMNS = {
    # ORM default datetime.now + explicit datetime.now()
    "batch_ingredients": (("created_at", APP_UTC),),
    # ORM default datetime.now; request body
    "batch_logs": (("timestamp", APP_UTC),),
    # ORM default/onupdate datetime.now
    "batch_schedule": (("created_at", APP_UTC), ("updated_at", APP_UTC)),
    # completed_at: request body (toISOString); the rest datetime.now
    "batch_tasks": (
        ("completed_at", APP_UTC),
        ("created_at", APP_UTC),
        ("updated_at", APP_UTC),
    ),
    # ORM default + explicit datetime.now()
    "batch_workflow_history": (("changed_at", APP_UTC),),
    # brew_date: request body / importer fromtimestamp / datetime.now;
    # created_at, updated_at: datetime.now
    "batches": (
        ("brew_date", APP_UTC),
        ("created_at", APP_UTC),
        ("updated_at", APP_UTC),
    ),
    # datetime.utcnow
    "beer_style_refresh_runs": (
        ("created_at", APP_UTC),
        ("finished_at", APP_UTC),
        ("started_at", APP_UTC),
    ),
    # server only (no code writes the table)
    "cost_analysis_summary": (("computed_at", DB_CLOCK),),
    # server only
    "fermentation_profiles": (("created_at", DB_CLOCK), ("updated_at", DB_CLOCK)),
    "fermentation_steps": (("created_at", DB_CLOCK),),
    "ingredient_substitute_entries": (
        ("created_at", DB_CLOCK),
        ("updated_at", DB_CLOCK),
    ),
    "ingredient_substitute_groups": (
        ("created_at", DB_CLOCK),
        ("updated_at", DB_CLOCK),
    ),
    # ORM default + explicit datetime.now()
    "inventory_transactions": (("created_at", APP_UTC),),
    # request body / datetime.now (all NULL on live)
    "inventory_yeasts": (
        ("expiry_date", APP_UTC),
        ("last_viability_check", APP_UTC),
        ("manufacture_date", APP_UTC),
    ),
    # server only
    "library_fermentables": (("created_at", DB_CLOCK), ("updated_at", DB_CLOCK)),
    "library_hops": (("created_at", DB_CLOCK), ("updated_at", DB_CLOCK)),
    "library_miscs": (("created_at", DB_CLOCK), ("updated_at", DB_CLOCK)),
    "library_yeasts": (("created_at", DB_CLOCK), ("updated_at", DB_CLOCK)),
    "price_history": (("recorded_at", DB_CLOCK),),
    "product_price_history": (("recorded_at", DB_CLOCK),),
    # created_at: server only; updated_at: server + datetime.utcnow;
    # last_validated_at: no writer
    "scraper_configurations": (
        ("created_at", DB_CLOCK),
        ("last_validated_at", APP_UTC),
        ("updated_at", APP_UTC),
    ),
    # created_at: server only; started/completed: datetime.utcnow
    "scraper_logs": (
        ("completed_at", APP_UTC),
        ("created_at", DB_CLOCK),
        ("started_at", APP_UTC),
    ),
    # created_at: server only; the others: server + datetime.utcnow
    "scraping_suppliers": (
        ("created_at", DB_CLOCK),
        ("last_scraped_at", APP_UTC),
        ("updated_at", APP_UTC),
    ),
    # server only
    "stock_items": (("created_at", DB_CLOCK), ("updated_at", DB_CLOCK)),
    # created_at: server only; transaction_date: datetime.now / request body /
    # server default for the importer
    "stock_transactions": (
        ("created_at", DB_CLOCK),
        ("transaction_date", APP_UTC),
    ),
    # created_at: server only; the others: datetime.utcnow, with a server
    # default on first_seen_at / last_seen_at / updated_at
    "supplier_products": (
        ("created_at", DB_CLOCK),
        ("disappeared_at", APP_UTC),
        ("first_seen_at", APP_UTC),
        ("last_seen_at", APP_UTC),
        ("matched_at", APP_UTC),
        ("updated_at", APP_UTC),
    ),
    # server only
    "suppliers": (("created_at", DB_CLOCK), ("updated_at", DB_CLOCK)),
    # created_at / updated_at: server only; ordered/shipped/received:
    # datetime.now
    "wanted_items": (
        ("created_at", DB_CLOCK),
        ("ordered_at", APP_UTC),
        ("received_at", APP_UTC),
        ("shipped_at", APP_UTC),
        ("updated_at", DB_CLOCK),
    ),
    # created_at: server only; updated_at: server + an aware
    # datetime.now(timezone.utc), which the driver stored in the session zone
    "water": (("created_at", DB_CLOCK), ("updated_at", APP_UTC)),
    # ORM default datetime.now; request body (0 rows on live)
    "yeast_harvests": (
        ("created_at", APP_UTC),
        ("harvest_date", APP_UTC),
        ("updated_at", APP_UTC),
        ("used_date", APP_UTC),
    ),
    "yeast_strains": (("created_at", APP_UTC), ("updated_at", APP_UTC)),
}


def _data_types(bind, table: str) -> dict:
    """``{column: data_type}`` for ``table`` as PostgreSQL has it now."""
    rows = bind.execute(
        sa.text(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = :table"
        ),
        {"table": table},
    )
    return {name: data_type for name, data_type in rows}


def _convert(from_type: str, to_sql: str) -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        # SQLite has no distinct timestamptz type: DateTime(timezone=True) and
        # DateTime are the same column there, so there is nothing to alter.
        return
    for table, columns in COLUMNS.items():
        types = _data_types(bind, table)
        clauses = [
            f'ALTER COLUMN "{column}" TYPE {to_sql} USING "{column}" AT TIME ZONE {zone}'
            for column, zone in columns
            # Only columns still in the starting type: re-applying AT TIME ZONE
            # to a converted column would move every row (module docstring).
            if types.get(column) == from_type
        ]
        if clauses:
            op.execute(f'ALTER TABLE "{table}" ' + ", ".join(clauses))


def upgrade() -> None:
    _convert(NAIVE, "timestamptz")


def downgrade() -> None:
    _convert(AWARE, "timestamp")
