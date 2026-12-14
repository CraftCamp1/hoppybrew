"""The packaging record a Brewfather batch carries, as batch columns (#656).

Brewfather keeps a batch's packaging on the batch itself: ``bottlingDate``
(epoch milliseconds), ``carbonationType`` and a few ``measured*`` keys. The
importer stores them in ``brewfather_data`` (``bottlingDate``,
``carbonation.type``, ``measured.*``) and, since #656, also writes them into
the packaging columns ``0064`` added. A one-off backfill (#656) filled the
same columns for batches imported before that.

The rules are the ones the one-time ``0065`` backfill used on the batches
imported in April 2026, so a batch imported today gets the same record those
did:

- ``packaging_date`` is ``bottlingDate`` read as a calendar day in
  ``Europe/Oslo``. Date-only entries in Brewfather are local midnight, which
  is 22:00 or 23:00 the day before in UTC; ``0065``'s docstring has the
  measurement.
- ``carbonation_method``: ``Keg (Force)`` -> ``forced``, ``Sugar`` ->
  ``priming``. Any other value is left unset.
- ``package_type``: ``keg`` for ``Keg (Force)`` only. ``Sugar`` does not say
  whether it went into bottles or a primed keg.
- ``measured_og`` (only above 1.0: 1.0 is Brewfather's placeholder),
  ``measured_fg``, ``measured_abv``, ``packaged_volume_l``
  (``measuredBottlingSize``).
- ``measuredBottlingTemp`` goes to ``priming_temp_c`` for a primed batch and
  to ``carb_temp_c`` for a force-carbonated one.

Not written, because Brewfather has no value for them or the value is not
the brewer's: ``carb_pressure_psi`` (``carbonationForce`` is Brewfather's
derived default), ``target_co2_volumes``, ``priming_sugar_type``,
``priming_sugar_g`` and ``ready_to_drink_date``.

**Only for a batch that was packaged.** A Brewfather batch still being
planned, brewed or fermented carries the recipe's default carbonation type
and, possibly, a bottling date that is a plan. Presented as a packaging
record those would be facts nobody recorded, so for those statuses nothing
is mapped.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any, Dict, Optional
from zoneinfo import ZoneInfo

from Database.enums import BatchStatus

#: The zone Brewfather's dates were entered in (``0065``).
BREWER_TIMEZONE = ZoneInfo("Europe/Oslo")

#: Brewfather's ``carbonationType`` -> ``batches.carbonation_method``.
CARBONATION_TYPE_MAP = {
    "Keg (Force)": "forced",
    "Sugar": "priming",
}

#: Brewfather's ``carbonationType`` -> ``batches.package_type``.
PACKAGE_TYPE_MAP = {
    "Keg (Force)": "keg",
}

#: An OG at or below this is a placeholder (1.000 is water), not a reading.
MIN_CREDIBLE_OG = 1.0

#: Statuses in which a batch has been packaged. Brewfather's "Conditioning"
#: comes after bottling, so it counts.
PACKAGED_STATUSES = frozenset(
    {
        BatchStatus.CONDITIONING.value,
        BatchStatus.PACKAGING.value,
        BatchStatus.COMPLETE.value,
        BatchStatus.ARCHIVED.value,
    }
)

#: Every column ``packaging_values`` can return.
COLUMNS = (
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


def _as_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, (str, bytes)):
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError):
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _as_float(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def bottling_day(value: Any) -> Optional[date]:
    """Epoch milliseconds -> the calendar day in ``Europe/Oslo``.

    ``0``, ``None`` and ``""`` all mean unset in Brewfather's export.
    """
    if not value or isinstance(value, bool):
        return None
    try:
        milliseconds = int(value)
    except (TypeError, ValueError):
        return None
    try:
        return datetime.fromtimestamp(milliseconds / 1000.0, tz=BREWER_TIMEZONE).date()
    except (OverflowError, OSError, ValueError):
        return None


def packaging_values(brewfather_data: Any, status: Optional[str]) -> Dict[str, Any]:
    """The packaging columns for one batch, by column name.

    ``brewfather_data`` is the batch's stored blob (or the one the importer is
    about to store); ``status`` is the batch's HoppyBrew status. A column with
    no source value is left out, never returned as ``None``. Empty unless the
    status is one of ``PACKAGED_STATUSES``.
    """
    if status not in PACKAGED_STATUSES:
        return {}

    data = _as_dict(brewfather_data)
    measured = data.get("measured") if isinstance(data.get("measured"), dict) else {}
    carbonation = (
        data.get("carbonation") if isinstance(data.get("carbonation"), dict) else {}
    )
    carbonation_type = carbonation.get("type")

    values: Dict[str, Any] = {}

    packaged = bottling_day(data.get("bottlingDate"))
    if packaged is not None:
        values["packaging_date"] = packaged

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
    if original_gravity is not None and original_gravity > MIN_CREDIBLE_OG:
        values["measured_og"] = original_gravity

    final_gravity = _as_float(measured.get("measuredFg"))
    if final_gravity is not None:
        values["measured_fg"] = final_gravity

    volume = _as_float(measured.get("measuredBottlingSize"))
    if volume is not None:
        values["packaged_volume_l"] = volume

    temperature = _as_float(measured.get("measuredBottlingTemp"))
    if temperature is not None:
        if method == "priming":
            values["priming_temp_c"] = temperature
        elif method == "forced":
            values["carb_temp_c"] = temperature

    return values
