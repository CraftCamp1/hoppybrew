"""Gravity and temperature unit conversions for incoming device readings.

HoppyBrew stores one representation of each quantity: specific gravity and
degrees Celsius. A brewing device reports whatever its firmware is configured
for -- an iSpindel sends gravity in SG or in degrees Plato depending on a
setting on the device, and temperature in C, F or K with the unit named in the
body.

Two rules this module exists to enforce:

1. **The gravity unit is declared, never inferred.** The tempting shortcut is
   to read the magnitude ("below 1.2 must be specific gravity"). It is wrong
   exactly where a brewer cares most: a fully attenuated light beer reads
   about 1.5-2.5 degrees Plato, which that rule records as a specific gravity
   of 1.0015-1.0025 and draws as a finished fermentation at the wrong value.
   So the unit comes from the device's own configuration and an unrecognised
   unit means "already specific gravity", which is the only safe default --
   it passes the number through unchanged instead of transforming it wrongly.
2. **Missing stays missing.** ``None`` in gives ``None`` out. A reading with no
   gravity is a reading with no gravity, never a reading of 0.

Formulas and their sources are cited beside each function; the reference values
they are checked against live in ``tests/test_modules/test_unit_conversions.py``.
"""

from __future__ import annotations

from typing import Optional

# Accepted spellings of the Plato unit, lower-cased and stripped. Everything
# else -- including "sg", an empty string and nonsense -- means specific
# gravity, i.e. pass the number through.
_PLATO_UNITS = {"p", "plato", "degp", "deg_p", "brix", "bx"}

# 0 C in kelvin, by the SI definition of the degree Celsius (BIPM SI Brochure,
# 9th ed.: ``t/degC = T/K - 273.15``). The one copy: device readings in kelvin
# and the hop-stand isomerisation rate (``brewing_calculations``) both use it.
ZERO_CELSIUS_IN_KELVIN = 273.15


def plato_to_sg(plato: float) -> float:
    """Degrees Plato -> specific gravity.

    ``SG = 1 + P / (258.6 - (P / 258.2) * 227.1)``

    The standard Plato/SG relation (Brewer's Friend's published conversion, and
    the same relation Brewfather and BeerSmith apply to a gravity entered in
    Plato). Cross-checked against the ASBC extract table: 10.00 P = 1.0400 and
    20.00 P = 1.0829.

    Brix is treated as Plato. They are defined against different reference
    substances (sucrose vs. maltose extract) and differ in the third decimal of
    SG across the brewing range, which is below the repeatability of the
    floating-sensor measurement this feeds.
    """
    return 1.0 + plato / (258.6 - (plato / 258.2) * 227.1)


def sg_to_plato(sg: float) -> float:
    """Specific gravity -> degrees Plato: the exact inverse of ``plato_to_sg``.

    Found by bisection rather than with one of the published cubic
    approximations, so a Plato worked out here turns back into the same
    specific gravity to the last decimal. 1.040 is 9.99 P, 1.060 is 14.74 P.

    Moved here from ``modules/ispindel_calibration.py`` (#542) so the yeast
    starter's Plato and the iSpindel calibration's are one conversion; the
    starter used to divide gravity points by 4, which reads 15.0 P for 1.060.
    """
    low, high = -20.0, 80.0
    for _ in range(100):
        middle = (low + high) / 2.0
        if plato_to_sg(middle) < sg:
            low = middle
        else:
            high = middle
    return (low + high) / 2.0


def sg_from(value: Optional[float], units: Optional[str]) -> Optional[float]:
    """A device-reported gravity as specific gravity, per the declared unit.

    ``units`` is the device's ``configuration.gravity_unit``. Anything not
    recognised as Plato is taken to be specific gravity already (see the module
    docstring: guessing is worse than passing through).
    """
    if value is None:
        return None
    if _normalise(units) in _PLATO_UNITS:
        return plato_to_sg(value)
    return value


def celsius_from(value: Optional[float], units: Optional[str]) -> Optional[float]:
    """A device-reported temperature in degrees Celsius.

    ``F -> C = (F - 32) * 5/9`` is fixed by the definition of the Fahrenheit
    scale; ``K -> C = K - 273.15`` by the SI definition of the degree Celsius
    (BIPM SI Brochure, 9th ed.: ``t/degC = T/K - 273.15``). Neither is an
    approximation.

    ``units`` is the iSpindel's own ``temp_units`` field. An absent or
    unrecognised unit means Celsius, which is what the firmware's own default
    reports and what the rest of HoppyBrew stores.
    """
    if value is None:
        return None
    unit = _normalise(units)
    if unit in {"f", "fahrenheit"}:
        return (value - 32.0) * 5.0 / 9.0
    if unit in {"k", "kelvin"}:
        return value - ZERO_CELSIUS_IN_KELVIN
    return value


def _normalise(units: Optional[str]) -> str:
    return (units or "").strip().lower()


__all__ = [
    "ZERO_CELSIUS_IN_KELVIN",
    "plato_to_sg",
    "sg_to_plato",
    "sg_from",
    "celsius_from",
    "is_plato_unit",
]


def is_plato_unit(units: Optional[str]) -> bool:
    """Does this device report gravity in Plato? (For labelling a stored row.)"""
    return _normalise(units) in _PLATO_UNITS
