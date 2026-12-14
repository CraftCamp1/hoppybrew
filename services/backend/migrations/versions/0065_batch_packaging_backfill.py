"""batches: fill the packaging columns from brewfather_data (#399).

``0064`` added the columns; this copies into them what 33 of
live's 34 batches have been carrying inside ``brewfather_data`` since the
2026-04-21 Brewfather import.

A data migration rather than a read-time mapping, for the reason in 3.4: the
values mean exactly what the columns mean (``bottlingDate`` *is* the packaging
date), and a read-time mapping would make every consumer -- the packaging card,
the calendar, the dashboard, a future "what is ready to drink" view -- carry an
``if JSON else column`` branch forever. ``brewfather_data`` is **not modified**,
so the raw record survives untouched and the downgrade can restore the prior
state exactly.

Counts, measured on a read-only ``pg_dump`` of ``hoppybrew-db`` taken
2026-10-21 08:30 CEST and restored into a throwaway PostgreSQL. These reproduce
the design note's table exactly except where noted.

**33 distinct rows** are UPDATEd. Per column:

===========================  =========================================  =====
target column                source                                     rows
===========================  =========================================  =====
``packaging_date``           ``bottlingDate``, epoch ms -> date            33
``measured_abv``             ``measured.measuredAbv``                      33
``carbonation_method``       ``carbonation.type``                          33
``package_type``             ``carbonation.type`` = ``Keg (Force)``        26
``measured_og``              ``measured.measuredOg``, where > 1.0          18
``packaged_volume_l``        ``measured.measuredBottlingSize``              5
``measured_fg``              ``measured.measuredFg``                        4
``priming_temp_c``           ``measured.measuredBottlingTemp``              1
``carb_temp_c``              ``measured.measuredBottlingTemp``              0
===========================  =========================================  =====

``carbonation_method``'s 33 are 26 ``Keg (Force)`` -> ``forced`` and 7
``Sugar`` -> ``priming``.

Every write is conditional on the column still being NULL, so a re-run is a
no-op and a partially applied migration completes rather than overwrites.

``measuredBottlingTemp`` is mapped **by method, not straight to carb_temp_c**
---------------------------------------------------------------------------
There is one such row, batch id 24, value 20, and its ``carbonation.type`` is
``Sugar`` with no ``force``. So the 20 C is the beer temperature at bottling --
the input to the priming residual-CO2 term -- and not a keg serving
temperature. Sending it to ``carb_temp_c`` would put a priming temperature in a
forced-carbonation field on a batch that was never force-carbonated. The
mapping therefore branches: ``Sugar`` -> ``priming_temp_c`` (1 row today),
``Keg (Force)`` -> ``carb_temp_c`` (0 rows today).

Five things this does **not** write, each a deliberate decision not to invent data
---------------------------------------------------------------------------------
- **``carb_pressure_psi``: not backfilled.** The unit *is* psi, so a backfill is
  possible. But 22 of the 26 ``carbonation.force`` values are the identical
  ``10.8``, which inverting the corrected pressure fit shows is 2.40 volumes at
  4 C -- Brewfather's derived default for its own default 2.4-volume target, not
  a pressure the brewer chose or measured. Writing it would put a number they
  never picked into 22 permanent batch records and dress it up as a measurement. The
  method (``forced``) is real and is written; the pressure is not, and the
  packaging card says "pressure not recorded".
- **``package_type`` for the 7 ``Sugar`` rows: left NULL.** ``Sugar`` means
  priming, which on the original install almost certainly means bottles -- but a keg can be
  primed, so that is an inference and not data. The 26 ``Keg (Force)`` rows are
  unambiguous and get ``keg``.
- **``target_co2_volumes``: no source.** Brewfather's target is not among the
  keys the importer copies.
- **``ready_to_drink_date``: no source.** Synthesising one is precisely the bug
  the calendar has today, where ``brew_date + 30`` is presented as fact for 32
  batches. A missing date stays missing.
- **``priming_sugar_type`` and ``priming_sugar_g``: not imported.** The 7
  ``Sugar`` batches carry no sugar type and no amount anywhere in
  ``brewfather_data``; the importer does not copy those keys. Priming detail for
  the bottled batches simply does not exist in HoppyBrew, so the card shows the
  method as "priming" with the amount "not recorded".

Two measurements where the design note stops short
--------------------------------------------------
**1. The epoch needs a timezone, and the choice moves 9 of the 33 dates by a
day.** 3.4 says "epoch ms -> date" and leaves it there. Measured: 9 of the 33
``bottlingDate`` values fall on a different calendar day in UTC than in
``Europe/Oslo`` -- ids 5, 7, 14, 15, 17, 18, 22, 26, 30. Those 9 are *exactly*
the 9 whose UTC time has ``minute = 0``, and *exactly* the 9 that land on
``00:00`` in ``Europe/Oslo``: nine date-only entries typed into Brewfather as a
local calendar day (id 14 is ``2021-04-28 22:00`` UTC = ``2021-04-29 00:00``
CEST). Every other row carries arbitrary minutes, i.e. a real "bottling now"
timestamp. Reading the epoch in UTC would record all nine one day **before** the
day he chose.

So the conversion is done in ``Europe/Oslo``, named explicitly rather than left
to the container's ``TZ``. That also matches how the rest of the row was
imported: ``brewfather_importer._ms_to_datetime`` uses
``datetime.fromtimestamp``, i.e. local time, which is where ``brew_date``'s own
local-midnight artefacts come from (id 24's ``brew_date`` is
``2022-05-14 22:00:00``). One hardcoded zone is honest for a one-user app; the
day there is a second user it becomes a setting.

**2. ``measuredOg`` is on 19 rows but one of them is 1.0, which is water.** Id
27 has ``measuredOg = 1``, no ``measuredFg``, and ``measuredAbv = 5.9``: a
Brewfather placeholder, not a measurement. It is skipped, so ``measured_og``
gets **18** rows rather than the note's 19, by the note's own rule for
``tasteRating = 0`` -- a value indistinguishable from "never measured" must not
be stored, and the house rule is that a missing value is never shown as 0.
Stored as 1.000 it would render as a real OG and would make ``calculate_abv``
raise (``og <= fg``) for anyone who later filled in an FG. See
``_MIN_CREDIBLE_OG``.

Batch 24: one of the 33 rows will look wrong afterwards
------------------------------------------------------
Batch id 24's ``bottlingDate`` is 2022-04-26 against a ``brew_date`` of
2022-05-14 -- bottled 18 days *before* it was brewed. The backfill **writes it
anyway**: it is the brewer's own record, and silently dropping their data is
worse than showing it.

The upgrade logs a WARNING naming every such row. The ids are **measured**, by
comparing the date this revision writes against that row's own ``brew_date``,
rather than asserted about a hard-coded id -- on live the list is exactly
``[24]``, and on any other database the warning still says something true
instead of making a claim about whichever batch happens to be row 24.

So after this migration **1 of the 33 packaged batches shows a packaging date
earlier than its brew date. That is pre-existing bad data in the 2021-2024
Brewfather records, not a defect in this migration.** The packaging form gets a
soft warning (not a block) for the same condition, so it cannot be entered
again by hand. Id 24 is also the single ``measuredBottlingTemp`` row, so the one
anomalous row is the same row that carries the one method-sensitive mapping.

Revision ID: 0065_batch_packaging_backfill
Revises: 0064_batch_packaging_cols
Create Date: 2026-10-21
"""

import json
import logging
from datetime import date, datetime
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0065_batch_packaging_backfill"
down_revision = "0064_batch_packaging_cols"
branch_labels = None
depends_on = None

logger = logging.getLogger("alembic.runtime.migration")

TABLE = "batches"

# The zone these epochs were entered in. See the module docstring: reading them
# in UTC instead moves 9 of the 33 dates one day earlier than the day the
# brewer picked.
BREWER_TIMEZONE = ZoneInfo("Europe/Oslo")

# Brewfather's carbonation vocabulary -> ours.
CARBONATION_TYPE_MAP = {
    "Keg (Force)": "forced",
    "Sugar": "priming",
}

# Only ``Keg (Force)`` implies a vessel. ``Sugar`` does not: a keg can be
# primed, so bottles would be an inference.
PACKAGE_TYPE_MAP = {
    "Keg (Force)": "keg",
}

# A gravity at or below this is a placeholder rather than a reading: 1.000 is
# water. One live row (id 27) carries exactly 1.
_MIN_CREDIBLE_OG = 1.0

# Every column this revision can write, in the order it writes them. The
# downgrade walks the same list.
BACKFILLED_COLUMNS = (
    "packaging_date",
    "package_type",
    "packaged_volume_l",
    "measured_og",
    "measured_fg",
    "measured_abv",
    "carbonation_method",
    "priming_temp_c",
    "carb_temp_c",
)

# On live this is batch id 24, and only batch id 24. It is **not** hard-coded:
# the ids are measured per row by comparing the date this revision writes
# against that row's own ``brew_date``, so the warning says something true on
# any database rather than making a claim about row 24 wherever it runs.


def _as_dict(value):
    """``brewfather_data`` as a dict, whatever the driver handed back.

    psycopg deserialises ``json``/``jsonb`` for us; a text-typed column or
    another driver would not.
    """
    if isinstance(value, dict):
        return value
    if isinstance(value, (str, bytes)):
        try:
            parsed = json.loads(value)
        except (ValueError, TypeError):
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _as_float(value):
    """A JSON number as a float, or ``None`` for anything that is not one."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _ms_to_date(value):
    """Epoch milliseconds -> the calendar date it was in ``Europe/Oslo``.

    ``0``, ``None`` and an empty string all mean "unset" in Brewfather's
    export, which is why this tests truthiness rather than ``is not None``.
    """
    if not value:
        return None
    try:
        milliseconds = int(value)
    except (TypeError, ValueError):
        return None
    try:
        return datetime.fromtimestamp(
            milliseconds / 1000.0, BREWER_TIMEZONE
        ).date()
    except (OverflowError, OSError, ValueError):
        return None


def _as_date(value):
    """``brew_date`` as a ``date``, whatever shape the driver returned."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


def _desired_values(blob) -> dict:
    """What the backfill would write for one row, by column name.

    The single source of truth for both directions: ``upgrade`` writes these
    into NULL columns, and ``downgrade`` clears a column only where the stored
    value still equals what this returns. Keys are omitted entirely when there
    is no source value, so "no source" and "a source whose value is None" never
    get confused.
    """
    data = _as_dict(blob)
    measured = data.get("measured") or {}
    carbonation = data.get("carbonation") or {}
    carbonation_type = carbonation.get("type")

    values = {}

    packaging_date = _ms_to_date(data.get("bottlingDate"))
    if packaging_date is not None:
        values["packaging_date"] = packaging_date

    method = CARBONATION_TYPE_MAP.get(carbonation_type)
    if method is not None:
        values["carbonation_method"] = method

    package_type = PACKAGE_TYPE_MAP.get(carbonation_type)
    if package_type is not None:
        values["package_type"] = package_type

    abv = _as_float(measured.get("measuredAbv"))
    if abv is not None:
        values["measured_abv"] = abv

    original_gravity = _as_float(measured.get("measuredOg"))
    if original_gravity is not None and original_gravity > _MIN_CREDIBLE_OG:
        values["measured_og"] = original_gravity

    final_gravity = _as_float(measured.get("measuredFg"))
    if final_gravity is not None:
        values["measured_fg"] = final_gravity

    bottling_size = _as_float(measured.get("measuredBottlingSize"))
    if bottling_size is not None:
        values["packaged_volume_l"] = bottling_size

    # The method-branched mapping. ``measuredBottlingTemp`` is a beer
    # temperature when the batch was primed and a keg temperature when it was
    # force-carbonated; the two live in different columns because they feed
    # different calculations.
    bottling_temp = _as_float(measured.get("measuredBottlingTemp"))
    if bottling_temp is not None:
        if method == "priming":
            values["priming_temp_c"] = bottling_temp
        elif method == "forced":
            values["carb_temp_c"] = bottling_temp

    return values


def _rows(bind):
    """Every batch that could have something to migrate.

    ``brew_date`` comes along so the "packaged before it was brewed" warning
    can be measured per row instead of asserted about a hard-coded id.
    """
    columns = ", ".join(("id", "brew_date", "brewfather_data") + BACKFILLED_COLUMNS)
    return bind.execute(
        sa.text(
            "SELECT {columns} FROM {table} "  # nosec B608 # table and columns are module constants
            "WHERE brewfather_data IS NOT NULL ORDER BY id".format(
                columns=columns, table=TABLE
            )
        )
    ).mappings().all()


def _update(bind, batch_id: int, assignments: dict) -> None:
    sets = ", ".join("{c} = :{c}".format(c=column) for column in assignments)
    params = dict(assignments)
    params["row_id"] = batch_id
    bind.execute(
        sa.text(
            "UPDATE {table} SET {sets} WHERE id = :row_id".format(  # nosec B608 # column names are module constants; values are bound parameters
                table=TABLE, sets=sets
            )
        ),
        params,
    )


def upgrade() -> None:
    bind = op.get_bind()

    per_column = {column: 0 for column in BACKFILLED_COLUMNS}
    rows_touched = 0
    packaged_before_brewed = []

    for row in _rows(bind):
        desired = _desired_values(row["brewfather_data"])
        # Only where the column is still NULL: that is what makes a re-run a
        # no-op and what stops this from overwriting anything a brewer has
        # since typed in.
        assignments = {
            column: value
            for column, value in desired.items()
            if row[column] is None
        }
        if not assignments:
            continue
        _update(bind, row["id"], assignments)
        rows_touched += 1
        for column in assignments:
            per_column[column] += 1

        written_date = assignments.get("packaging_date")
        brewed = _as_date(row["brew_date"])
        if written_date is not None and brewed is not None and written_date < brewed:
            packaged_before_brewed.append((row["id"], written_date, brewed))

    for batch_id, packaged, brewed in packaged_before_brewed:
        logger.warning(
            "0065: batch id %s keeps its Brewfather packaging date %s, which "
            "is earlier than its brew date %s. Pre-existing bad data in the "
            "imported record, not a migration defect.",
            batch_id,
            packaged,
            brewed,
        )

    logger.info(
        "0065: filled packaging columns on %s batches (%s)",
        rows_touched,
        ", ".join(
            "{c}={n}".format(c=column, n=count)
            for column, count in per_column.items()
            if count
        )
        or "nothing to fill",
    )


def downgrade() -> None:
    """Clear only the values this revision wrote, and only if still untouched.

    What it restores, exactly: for every batch, each packaging column is set
    back to NULL **if and only if** its stored value still equals what
    ``_desired_values`` would compute from that row's ``brewfather_data``. A
    value a brewer has since changed through the packaging form -- or one that
    was never sourced from Brewfather at all -- is left alone, because a
    downgrade must not destroy data newer than itself.

    It does **not** touch ``brewfather_data`` (the upgrade never read it for
    anything but a copy), ``status``, ``batch_workflow_history`` or
    ``batch_tasks``. Nothing in this revision writes those.

    Note that ``0064``'s downgrade drops all 14 columns one step later, so a
    full ``downgrade 0063_devices_forward_state`` removes the packaging data
    whether this step cleared it or not. This step exists so that stopping at
    ``0064`` is a defined state rather than "the columns are there, full of
    values whose revision is no longer applied".
    """
    bind = op.get_bind()

    cleared_rows = 0
    for row in _rows(bind):
        desired = _desired_values(row["brewfather_data"])
        assignments = {
            column: None
            for column, value in desired.items()
            if row[column] is not None and row[column] == value
        }
        if not assignments:
            continue
        _update(bind, row["id"], assignments)
        cleared_rows += 1

    logger.info("0065 downgrade: cleared backfilled values on %s batches", cleared_rows)
