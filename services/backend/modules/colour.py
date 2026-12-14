"""
Beer and malt colour: the one place the scales are converted (GitHub #427).

Three scales are in play and until this module the codebase converted between
them in five places with four different constants:

* **SRM** (ASBC Beer-10): 12.7 x the absorbance at 430 nm in a 1/2 inch cell.
* **EBC** (Analytica-EBC 9.6): 25 x the absorbance at 430 nm in a 1 cm cell.
  Same wavelength, so the two differ only by the path length and the factor:
  ``EBC = SRM * 25 / 12.7 = SRM * 1.9685``, universally rounded to **1.97**.
* **Degrees Lovibond** (the Series 52 comparator scale maltsters quote malt
  colour in). The published relation to SRM is linear with an offset:
  ``SRM = 1.3546 * degL - 0.76`` (ASBC; reproduced in Palmer, "How to Brew",
  appendix on colour, and in every brewing calculator that offers the
  conversion).

Morey's equation (below) takes **degrees Lovibond**. Feeding it any other scale
without converting is the defect #427 was filed for.

What unit the app stores
------------------------
``STORED_MALT_COLOUR_UNIT`` says what ``recipe_fermentables.color`` (and the
batch copy, ``inventory_fermentables.color``) holds, and it is **SRM**.

That is not what #427 assumed (it says EBC), so it is argued here. The importer
writes Brewfather's ``color`` field unchanged, and Brewfather's ``color`` is
SRM: a malt sold as "Caramel 200" (200 EBC) arrives as 101.52 with
``lovibond`` 75.5 beside it, and 200 / 1.97 = 101.52 while
(101.52 + 0.76) / 1.3546 = 75.5. A black IPA arrives with a recipe colour of
24.6, which is a black IPA in SRM and a pale ale in EBC. BeerXML agrees: its
fermentable ``COLOR`` is Lovibond and its ``EST_COLOR`` is SRM.

If the stored data is ever migrated to EBC, this constant is the one line to
change; every caller goes through :func:`stored_malt_colour_to_lovibond`.

Every writer converts *into* that unit at the boundary, through
:func:`to_stored_malt_colour`: Brewfather's ``color`` is already SRM; BeerXML's
fermentable ``COLOR`` is degrees Lovibond (SRM for a liquid extract, as the
BeerXML 1.0 spec says), so the BeerXML importer and exporter convert with
:func:`beerxml_fermentable_colour_unit`.

The frontend mirror is ``services/nuxt3-shadcn/lib/colour.ts``. Both are
held to the same numbers by ``tests/fixtures/colour_reference.json``.

Where a stored colour came from
-------------------------------
Since ``0092_colour_source`` (#558) every writer also says who wrote the
number, in ``recipe_fermentables.color_source``,
``inventory_fermentables.color_source`` and ``recipes.est_color_source``
(:data:`COLOUR_SOURCES`). A non-NULL marker means the number went in through
a writer that puts it on the SRM scale. NULL means "written before 0092": most
such rows are SRM too, but a BeerXML malt imported before #557 holds the file's
Lovibond and a colour typed into the new-recipe form before #557 holds EBC,
and only ``tools.repair_colour_scale`` decides which. An edit that leaves the
number as it was keeps its marker (:func:`colour_source_after_edit`), so a
legacy number does not pass for a checked one because its row was saved.
"""

from __future__ import annotations

import math
from typing import Iterable, Literal, Optional, Tuple, Union

Number = Union[int, float]
ColourUnit = Literal["ebc", "srm", "lovibond"]

__all__ = [
    "EBC_PER_SRM",
    "LOVIBOND_SLOPE",
    "LOVIBOND_OFFSET",
    "STORED_MALT_COLOUR_UNIT",
    "srm_to_ebc",
    "ebc_to_srm",
    "lovibond_to_srm",
    "srm_to_lovibond",
    "ebc_to_lovibond",
    "lovibond_to_ebc",
    "to_lovibond",
    "stored_malt_colour_to_lovibond",
    "malt_colour_units",
    "to_stored_malt_colour",
    "stored_malt_colour_in",
    "beerxml_fermentable_colour_unit",
    "COLOUR_SOURCE_BREWFATHER",
    "COLOUR_SOURCE_BEERXML",
    "COLOUR_SOURCE_ENTERED",
    "COLOUR_SOURCE_COMPUTED",
    "COLOUR_SOURCE_BEERXML_REPAIRED",
    "COLOUR_SOURCE_ENTERED_REPAIRED",
    "COLOUR_SOURCES",
    "COLOUR_SOURCE_LENGTH",
    "colour_source_for",
    "colour_source_after_edit",
    "same_colour",
    "MOREY_COEFFICIENT",
    "MOREY_EXPONENT",
    "morey_srm",
    "calculate_srm_morey",
    "grist_colour_srm",
]

#: EBC = 1.97 * SRM. See the module docstring for where 1.97 comes from.
EBC_PER_SRM = 1.97

#: SRM = 1.3546 * degL - 0.76.
LOVIBOND_SLOPE = 1.3546
LOVIBOND_OFFSET = 0.76

#: The unit ``recipe_fermentables.color`` is stored in. See the module docstring.
STORED_MALT_COLOUR_UNIT: ColourUnit = "srm"

#: Who wrote a stored colour (``*.color_source``, ``recipes.est_color_source``).
#: The Brewfather importer (its ``color`` is SRM).
COLOUR_SOURCE_BREWFATHER = "brewfather"
#: The BeerXML importer, converting the file's Lovibond (#557).
COLOUR_SOURCE_BEERXML = "beerxml"
#: Typed into the app or sent to the API, in SRM (the new-recipe form converts
#: its EBC box since #557).
COLOUR_SOURCE_ENTERED = "entered"
#: Worked out by the app (Morey over the grain bill): ``est_color`` only.
COLOUR_SOURCE_COMPUTED = "computed"
#: ``tools.repair_colour_scale`` converted a pre-#557 BeerXML Lovibond to SRM.
COLOUR_SOURCE_BEERXML_REPAIRED = "beerxml-repaired"
#: ``tools.repair_colour_scale`` converted a pre-#557 typed EBC to SRM.
COLOUR_SOURCE_ENTERED_REPAIRED = "entered-repaired"
COLOUR_SOURCES = frozenset({
    COLOUR_SOURCE_BREWFATHER,
    COLOUR_SOURCE_BEERXML,
    COLOUR_SOURCE_ENTERED,
    COLOUR_SOURCE_COMPUTED,
    COLOUR_SOURCE_BEERXML_REPAIRED,
    COLOUR_SOURCE_ENTERED_REPAIRED,
})
#: The marker columns' width, VARCHAR(20).
COLOUR_SOURCE_LENGTH = 20

#: SRM = 1.4922 * MCU ** 0.6859 (Morey 1992). See :func:`morey_srm`.
MOREY_COEFFICIENT = 1.4922
MOREY_EXPONENT = 0.6859

# Malt colour units are defined in pounds of grain per US gallon of wort, so a
# metric grist converts inside the formula. The two exact SI conversions
# collapse into one factor: 2.2046226 lb/kg / 0.2641720 gal/L = 8.3454045.
_POUNDS_PER_KILOGRAM = 1.0 / 0.45359237
_GALLONS_PER_LITRE = 1.0 / 3.785411784
_MCU_PER_KG_DEGL_PER_LITRE = _POUNDS_PER_KILOGRAM / _GALLONS_PER_LITRE


def _non_negative(value: Number, name: str) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric.") from exc
    if math.isnan(numeric) or numeric < 0:
        raise ValueError(f"{name} cannot be negative.")
    return numeric


def _positive(value: Number, name: str) -> float:
    numeric = _non_negative(value, name)
    if numeric == 0:
        raise ValueError(f"{name} must be greater than zero.")
    return numeric


# --------------------------------------------------------------------------- #
# Scale conversions
# --------------------------------------------------------------------------- #


def srm_to_ebc(srm: Number) -> float:
    """EBC = SRM * 1.97."""
    return float(srm) * EBC_PER_SRM


def ebc_to_srm(ebc: Number) -> float:
    """SRM = EBC / 1.97."""
    return float(ebc) / EBC_PER_SRM


def lovibond_to_srm(lovibond: Number) -> float:
    """SRM = 1.3546 * degL - 0.76."""
    return LOVIBOND_SLOPE * float(lovibond) - LOVIBOND_OFFSET


def srm_to_lovibond(srm: Number) -> float:
    """degL = (SRM + 0.76) / 1.3546, the inverse of :func:`lovibond_to_srm`."""
    return (float(srm) + LOVIBOND_OFFSET) / LOVIBOND_SLOPE


def ebc_to_lovibond(ebc: Number) -> float:
    """degL = (EBC / 1.97 + 0.76) / 1.3546 -- through SRM, never around it.

    10 EBC is 4.31 degL. The two shortcuts this replaces gave 5.46
    (``(EBC + 0.76) / 1.97``, the offset applied on the wrong scale) and 10
    (no conversion at all).
    """
    return srm_to_lovibond(ebc_to_srm(ebc))


def lovibond_to_ebc(lovibond: Number) -> float:
    """EBC = (1.3546 * degL - 0.76) * 1.97."""
    return srm_to_ebc(lovibond_to_srm(lovibond))


def to_lovibond(colour: Number, unit: ColourUnit) -> float:
    """A malt colour in ``unit``, as the degrees Lovibond Morey's equation takes.

    The Lovibond/SRM relation has an offset, so it does not pass through zero:
    0 SRM would be 0.56 degL. A colour of exactly 0 means "no colour" (sugar,
    or a field nobody filled in), and stays 0 in every unit rather than
    becoming half a degree of malt colour.
    """
    value = _non_negative(colour, "colour")
    if value == 0:
        return 0.0
    if unit == "lovibond":
        return value
    if unit == "srm":
        return srm_to_lovibond(value)
    if unit == "ebc":
        return ebc_to_lovibond(value)
    raise ValueError("colour unit must be one of 'ebc', 'srm', 'lovibond'.")


def stored_malt_colour_to_lovibond(colour: Number) -> float:
    """A ``recipe_fermentables.color`` value, as degrees Lovibond."""
    return to_lovibond(colour, STORED_MALT_COLOUR_UNIT)


def _from_lovibond(lovibond: float, unit: ColourUnit) -> float:
    if lovibond == 0:
        return 0.0
    if unit == "lovibond":
        return lovibond
    # Below 0.56 degL the published line goes negative; nothing is paler
    # than water, so the floor is no colour.
    srm = max(lovibond_to_srm(lovibond), 0.0)
    return srm if unit == "srm" else srm_to_ebc(srm)


def to_stored_malt_colour(
    colour: Optional[Number], unit: ColourUnit
) -> Optional[float]:
    """A malt colour in ``unit``, as ``recipe_fermentables.color`` holds it.

    Every writer of that column goes through here, so a source that speaks
    another scale (BeerXML speaks Lovibond) cannot leave a number on the wrong
    scale in it. ``None`` (not given) stays ``None``.
    """
    if colour is None:
        return None
    return _from_lovibond(to_lovibond(colour, unit), STORED_MALT_COLOUR_UNIT)


def stored_malt_colour_in(
    colour: Optional[Number], unit: ColourUnit
) -> Optional[float]:
    """A ``recipe_fermentables.color`` value, on the ``unit`` scale."""
    if colour is None:
        return None
    return _from_lovibond(stored_malt_colour_to_lovibond(colour), unit)


def beerxml_fermentable_colour_unit(fermentable_type: Optional[str]) -> ColourUnit:
    """The scale a BeerXML 1.0 ``FERMENTABLE/COLOR`` is written on.

    The spec: "The color of the item in Lovibond Units (SRM for liquid
    extracts)", and its liquid extract is ``TYPE`` "Extract" ("Dry Extract"
    is the powder, which is Lovibond like the rest).
    """
    if (fermentable_type or "").strip().lower() == "extract":
        return "srm"
    return "lovibond"


def colour_source_for(colour: Optional[Number], source: str) -> Optional[str]:
    """The marker a writer stores beside ``colour``: none for no colour."""
    if source not in COLOUR_SOURCES:
        raise ValueError(f"unknown colour source {source!r}")
    return None if colour is None else source


def same_colour(a: Optional[Number], b: Optional[Number]) -> bool:
    """Whether two stored colours are one number (to float noise); ``None`` only equals ``None``."""
    if a is None or b is None:
        return a is None and b is None
    a, b = float(a), float(b)
    return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))


def colour_source_after_edit(
    old_colour: Optional[Number],
    old_source: Optional[str],
    new_colour: Optional[Number],
) -> Optional[str]:
    """The marker after an edit set a colour from ``old_colour`` to ``new_colour``.

    The number unchanged keeps the marker it had -- NULL included: a pre-#557
    BeerXML Lovibond that rode along in a save is still that Lovibond. A new
    number was entered (:data:`COLOUR_SOURCE_ENTERED`); no number, no marker.
    """
    if same_colour(old_colour, new_colour):
        return old_source if new_colour is not None else None
    return colour_source_for(new_colour, COLOUR_SOURCE_ENTERED)


def malt_colour_units(colour: Number, unit: ColourUnit) -> dict:
    """One malt colour on all three scales (``ebc``, ``srm``, ``lovibond``)."""
    lovibond = to_lovibond(colour, unit)
    if lovibond == 0:
        return {"ebc": 0.0, "srm": 0.0, "lovibond": 0.0}
    srm = lovibond_to_srm(lovibond)
    return {"ebc": srm_to_ebc(srm), "srm": srm, "lovibond": lovibond}


# --------------------------------------------------------------------------- #
# Morey
# --------------------------------------------------------------------------- #


def morey_srm(mcu: Number) -> float:
    """Beer colour in SRM from malt colour units.

        SRM = 1.4922 * MCU^0.6859

    Dan Morey, "Approximating SRM Beer Color" (1992); reproduced in Palmer,
    "How to Brew", in the chapter on colour. It is a fit to finished-beer
    measurements and Morey gives it as valid up to about 50 SRM; above that,
    and for any single beer, treat it as good to a couple of SRM, not a
    decimal.
    """
    units = _non_negative(mcu, "mcu")
    if units == 0:
        return 0.0
    return MOREY_COEFFICIENT * math.pow(units, MOREY_EXPONENT)


def calculate_srm_morey(
    grain_color: Number,
    grain_weight_kg: Number,
    batch_size_l: Number,
) -> float:
    """Morey for a single malt (or a grist given as one average colour).

        MCU = (grain weight in lb * colour in degrees Lovibond) / volume in gal

    MCU is an imperial quantity by definition, so the kilograms and litres are
    converted into it rather than the equation being refitted.

    Args:
        grain_color: colour in degrees **Lovibond**. Use :func:`to_lovibond`
            for a colour on another scale.
        grain_weight_kg: grain weight in kilograms.
        batch_size_l: batch size in litres.
    """
    color = _non_negative(grain_color, "grain_color")
    grain_weight = _non_negative(grain_weight_kg, "grain_weight_kg")
    batch_volume = _positive(batch_size_l, "batch_size_l")
    return morey_srm(
        _MCU_PER_KG_DEGL_PER_LITRE * grain_weight * color / batch_volume
    )


def grist_colour_srm(
    grist: Iterable[Tuple[Number, Number]],
    batch_size_l: Number,
    unit: Optional[ColourUnit] = None,
) -> Optional[float]:
    """Morey for a grain bill: the MCU of every malt summed, then the fit.

    MCU is additive, the exponent is not, so the malts are summed *before*
    Morey is applied -- which is also what makes this equal to the old
    "weighted average colour times total weight".

    Args:
        grist: ``(weight_kg, colour)`` pairs.
        batch_size_l: batch size in litres.
        unit: the scale the colours are on; ``None`` means "as stored"
            (:data:`STORED_MALT_COLOUR_UNIT`).

    Returns:
        SRM, or ``None`` when no malt has both a weight and a colour -- a
        recipe with no grain bill has no computed colour, which is not the
        same as a colourless beer.
    """
    batch_volume = _positive(batch_size_l, "batch_size_l")
    colour_unit = unit or STORED_MALT_COLOUR_UNIT
    mcu = 0.0
    counted = 0
    for weight_kg, colour in grist:
        if weight_kg is None or colour is None:
            continue
        try:
            weight = float(weight_kg)
            lovibond = to_lovibond(colour, colour_unit)
        except (TypeError, ValueError):
            continue
        if math.isnan(weight) or weight < 0:
            continue
        counted += 1
        mcu += _MCU_PER_KG_DEGL_PER_LITRE * weight * lovibond / batch_volume
    if not counted:
        return None
    return morey_srm(mcu)
