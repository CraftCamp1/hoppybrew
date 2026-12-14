"""
Mash pH estimate from the brewing water *and* the grain bill (GitHub #429).

This is the only mash pH model in HoppyBrew. It replaces three that disagreed:
a fixed 5.8 shifted by RA/50 that never looked at the grist (this backend), the
same with a flat 30 ppm per kilogram of any grain (the Tools page), and a third
copy of the first on the brew-day screen.

The model
---------
Kai Troester, "The effect of brewing water and grist composition on the pH of
the mash" (braukaiser.com, 2009), in the simplified form the EZ Water
Calculator spreadsheet (v3) made the usual homebrew one: every malt is given a
distilled-water pH and the grist's is the weight-average, which is Troester's
own rule for mixing base malts (his section 3.2). For crystal and roasted malt
Troester measured a titratable acidity instead (about 0.13 mEq/kg per EBC for
crystal; "roasted malts have a specific acidity of about 40 mEq/kg regardless
of their color"); the class pH values below are EZ Water's stand-ins for those,
which is what lets one average cover the whole grist.

1. **Each malt has a distilled-water mash pH** -- the pH it settles at when
   mashed alone in water with no minerals. Troester measured it malt by
   malt; the values per class below are the ones EZ Water uses, and the
   grist's is the weight-average.

   =================  =====================================================
   class              distilled-water pH
   =================  =====================================================
   base, by colour    5.75 below 2 degL (Pilsner), 5.70 to 3.2 (pale ale),
                      5.56 to 5 (Vienna), 5.43 above (Munich and darker)
   wheat              6.04
   crystal / caramel  5.22 - 0.00504 * degL  (darker is more acidic)
   roasted            4.71, whatever the colour
   =================  =====================================================

2. **Residual alkalinity moves it.** Kolbach's RA, in milliequivalents:

       RA = alkalinity - Ca / 3.5 - Mg / 7        (all in mEq/L)

   which in the ion concentrations a water report gives is
   ``HCO3/61.02 - Ca/(20.04*3.5) - Mg/(12.15*7)`` -- Palmer's "alkalinity -
   Ca/1.4 - Mg/1.7" in ppm as CaCO3. (The code this replaces divided the
   calcium **ppm** by 3.5, which understates calcium's effect 2.5 times.)

   How far a given RA moves the pH depends on how much water there is per
   kilogram of grain. Troester measured the slope at 2, 3, 4 and 5 L/kg
   (0.042, 0.058, 0.066 and 0.080 pH per mEq/L, Pilsner malt) and fitted

       pH per mEq/L = 0.013 * thickness + 0.013      (thickness in L/kg)

   which is the slope used here. Kolbach's often-quoted 0.084 (0.03 pH per
   degree dH) matched Troester's data at about 5 L/kg: Kolbach measured cast-out
   wort, which is thinner than a mash.

3. **Acidulated malt** is not averaged in: it is applied as Weyermann's
   rule of thumb, 0.1 pH down for each 1 % of the grist.

What the app does not store, and what is assumed instead
--------------------------------------------------------
A malt's distilled-water pH is a property of the malt (and of the maltster,
and of the crop year). HoppyBrew has no column for it, so each malt is put in
a class from its **name and colour** and given the class value above:

* acidulated -- the name says so (acid, acidulated, sauer);
* roasted -- the name says so (roast, chocolate, black, carafa, patent...) or
  the colour is 180 degL or more;
* crystal -- the name says so (crystal, caramel, cara..., special B) or the
  colour is 15 degL or more and the name is not a kilned malt's (Munich,
  Vienna, melanoidin, amber, biscuit, a "red" malt...);
* wheat -- the name says so;
* base -- everything else, by colour band;
* sugars and extracts are left out of the grist altogether: they neither
  buffer nor acidify the mash.

A caller that knows better can pass ``kind`` for a malt and skip the guess.

Known limits -- read these before trusting a second decimal
-----------------------------------------------------------
* **Accuracy is about +/- 0.1 to 0.2 pH** for pale and amber grists and worse
  for dark ones. Troester found only a loose link between a base malt's
  colour and its distilled-water pH (r2 = 0.54; lightly kilned malts of about
  4 EBC ranged from 5.56 to 6.04) and wrote that "the distilled water mash pH
  of a given base malt needs to be known if a reasonably accurate mash pH
  prediction is expected". HoppyBrew does not know it, so it guesses from the
  class. A pH meter in the mash is the measurement; this is the starting
  guess.
* Troester's slopes were measured on **pulverised** grist. With a normal
  crush the water's effect was larger -- for Pilsner malt at 4 L/kg, 0.094
  pH per mEq/L at a 1.2 mm mill gap against 0.063 pulverised -- so with
  alkaline water the real mash tends to sit somewhat higher than this.
* The pH is at **room temperature** (a cooled sample), which is how mash pH
  targets such as 5.2-5.6 are quoted. The same mash reads about 0.3 lower at
  mash temperature.
* The class values are averages. Two Pilsner malts can differ by 0.1 on their
  own, and a maltster's certificate of analysis beats every number here.
* The RA slope was measured at 2 to 5 L/kg. Outside that range it is
  extrapolated, and the result carries a note saying so.
* **Acid additions are not modelled** (lactic, phosphoric), nor is undissolved
  chalk. Salt additions are, as long as they are in the water profile passed
  in.
* Malt colour precision matters for crystal malts only (0.005 pH per degL).
"""

from __future__ import annotations

import math
import re
from typing import Iterable, List, Mapping, Optional, Union

from modules.colour import ColourUnit, STORED_MALT_COLOUR_UNIT, to_lovibond

Number = Union[int, float]

__all__ = [
    "MALT_KINDS",
    "DEFAULT_MASH_THICKNESS_L_PER_KG",
    "TYPICAL_UNCERTAINTY_PH",
    "residual_alkalinity_meq_l",
    "ra_ph_slope",
    "classify_malt",
    "malt_distilled_water_ph",
    "estimate_mash_ph",
]

MALT_KINDS = ("base", "wheat", "crystal", "roast", "acidulated", "non_malt")

#: Used when the caller does not say how much mash water there is. The same
#: 3 L/kg the strike-water calculator defaults to.
DEFAULT_MASH_THICKNESS_L_PER_KG = 3.0

#: What to show beside the estimate. See "Known limits" above.
TYPICAL_UNCERTAINTY_PH = 0.15

# Equivalent weights, mg per mEq.
_EQ_BICARBONATE = 61.016
_EQ_CALCIUM = 40.078 / 2
_EQ_MAGNESIUM = 24.305 / 2
_EQ_CACO3 = 100.087 / 2

# Distilled-water mash pH by class. See the module docstring.
_BASE_PH_BANDS = (
    (2.0, 5.75),   # Pilsner
    (3.2, 5.70),   # pale ale / 2-row
    (5.0, 5.56),   # Vienna
)
_BASE_PH_DARK = 5.43   # Munich and darker kilned malts
_WHEAT_PH = 6.04
_CRYSTAL_PH_AT_ZERO = 5.22
_CRYSTAL_PH_PER_LOVIBOND = 0.00504
_ROAST_PH = 4.71

# Colour thresholds for the guess, in degrees Lovibond.
_CRYSTAL_FROM_LOVIBOND = 15.0
_ROAST_FROM_LOVIBOND = 180.0

#: pH per 1 % of the grist that is acidulated malt.
_ACID_MALT_PH_PER_PERCENT = 0.1

# Troester (2009), figure 17: pH per mEq/L of RA = 0.013 * L/kg + 0.013,
# fitted to measurements at 2 to 5 L/kg.
_SLOPE_PER_L_PER_KG = 0.013
_SLOPE_AT_ZERO = 0.013
_MEASURED_THICKNESS_L_PER_KG = (2.0, 5.0)

_ACID_NAME = re.compile(r"acid|sauer", re.IGNORECASE)
_ROAST_NAME = re.compile(
    r"roast|chocolate|choc\b|black|carafa|r[oö]st|patent|coffee", re.IGNORECASE
)
_CRYSTAL_NAME = re.compile(
    r"crystal|caramel|karamel|\bcara|special\s*b\b", re.IGNORECASE
)
# Kilned malts that are darker than the crystal threshold but are not crystal.
_KILNED_NAME = re.compile(
    r"munich|m[uü]nch|vienna|wien|melano|aromatic|biscuit|amber|abbey|\bred\b",
    re.IGNORECASE,
)
_WHEAT_NAME = re.compile(r"wheat|weizen|hvede|p[sš]eni", re.IGNORECASE)
_NON_MALT_NAME = re.compile(
    r"sugar|dextrose|sucrose|honey|syrup|sirup|lactose|candi|molasses"
    r"|maltodextrin|\bextract\b|\bdme\b|\blme\b",
    re.IGNORECASE,
)
_NON_MALT_TYPE = re.compile(r"sugar|extract|honey|syrup", re.IGNORECASE)


def _non_negative(value: Number, name: str) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric.") from exc
    if math.isnan(numeric) or numeric < 0:
        raise ValueError(f"{name} cannot be negative.")
    return numeric


def residual_alkalinity_meq_l(
    calcium: Number, magnesium: Number, bicarbonate: Number
) -> float:
    """Kolbach's residual alkalinity in mEq/L, from ion concentrations in ppm.

    Multiply by 50.04 for "ppm as CaCO3", the unit water reports and Palmer
    use. Negative is normal for soft or gypsum-treated water: it means the
    calcium more than cancels the bicarbonate.
    """
    ca = _non_negative(calcium, "calcium")
    mg = _non_negative(magnesium, "magnesium")
    hco3 = _non_negative(bicarbonate, "bicarbonate")
    return hco3 / _EQ_BICARBONATE - ca / _EQ_CALCIUM / 3.5 - mg / _EQ_MAGNESIUM / 7.0


def ra_ph_slope(mash_thickness_l_per_kg: Number) -> float:
    """pH change per mEq/L of residual alkalinity, at a mash thickness.

    Troester's fit, ``0.013 * thickness + 0.013``: 0.039 at 2 L/kg and 0.065
    at 4 L/kg. A thin mash has more water, so more alkalinity, per kilogram of
    the malt that has to buffer it.
    """
    thickness = _non_negative(mash_thickness_l_per_kg, "mash_thickness_l_per_kg")
    if thickness == 0:
        raise ValueError("mash_thickness_l_per_kg must be greater than zero.")
    return _SLOPE_PER_L_PER_KG * thickness + _SLOPE_AT_ZERO


def classify_malt(
    name: Optional[str], colour_lovibond: Number, ingredient_type: Optional[str] = None
) -> str:
    """Put a malt in one of :data:`MALT_KINDS` from its name and colour.

    This is a guess, made because the app stores no acidity per malt. The name
    is asked first and the colour settles what the name leaves open.
    """
    label = name or ""
    if ingredient_type and _NON_MALT_TYPE.search(ingredient_type):
        return "non_malt"
    if _NON_MALT_NAME.search(label):
        return "non_malt"
    if _ACID_NAME.search(label):
        return "acidulated"
    if _ROAST_NAME.search(label):
        return "roast"
    if _CRYSTAL_NAME.search(label):
        return "crystal"
    colour = _non_negative(colour_lovibond, "colour")
    if colour >= _ROAST_FROM_LOVIBOND:
        return "roast"
    if colour >= _CRYSTAL_FROM_LOVIBOND and not _KILNED_NAME.search(label):
        return "crystal"
    if _WHEAT_NAME.search(label):
        return "wheat"
    return "base"


def malt_distilled_water_ph(kind: str, colour_lovibond: Number) -> Optional[float]:
    """The class value from the table in the module docstring.

    ``None`` for the two kinds that are not averaged into the grist pH:
    acidulated malt (applied as a shift) and non-malt fermentables (left out).
    """
    colour = _non_negative(colour_lovibond, "colour")
    if kind == "base":
        for upper, ph in _BASE_PH_BANDS:
            if colour < upper:
                return ph
        return _BASE_PH_DARK
    if kind == "wheat":
        return _WHEAT_PH
    if kind == "crystal":
        return _CRYSTAL_PH_AT_ZERO - _CRYSTAL_PH_PER_LOVIBOND * colour
    if kind == "roast":
        return _ROAST_PH
    if kind in ("acidulated", "non_malt"):
        return None
    raise ValueError(f"kind must be one of {list(MALT_KINDS)}.")


def estimate_mash_ph(
    water_profile: Mapping[str, Number],
    grist: Iterable[Mapping[str, object]],
    mash_water_l: Optional[Number] = None,
    target_ph: Number = 5.4,
    colour_unit: Optional[ColourUnit] = None,
) -> dict:
    """Estimate room-temperature mash pH. See the module docstring for the model.

    Args:
        water_profile: the mash water's ``calcium``, ``magnesium`` and
            ``bicarbonate`` in ppm (other ions are ignored).
        grist: one mapping per fermentable with ``weight_kg`` and ``color``,
            and optionally ``name``, ``type`` (the ingredient type, used only
            to leave sugars out) and ``kind`` (one of :data:`MALT_KINDS`, to
            overrule the guess).
        mash_water_l: mash (strike) water in litres. Without it the thickness
            is assumed to be 3 L/kg and the result says so.
        target_ph: the pH the brewer is aiming for.
        colour_unit: the scale ``color`` is on; ``None`` means as stored.

    Returns:
        ``estimated_ph``, the ``grist_ph`` it started from, the residual
        alkalinity in both units, the thickness used, how each malt was
        classified, and ``notes`` -- the assumptions this particular estimate
        leaned on.
    """
    for key in ("calcium", "magnesium", "bicarbonate"):
        if key not in water_profile or water_profile[key] is None:
            raise ValueError(f"water_profile must contain '{key}'.")
    target = _non_negative(target_ph, "target_ph")
    unit = colour_unit or STORED_MALT_COLOUR_UNIT

    ra_meq = residual_alkalinity_meq_l(
        water_profile["calcium"],
        water_profile["magnesium"],
        water_profile["bicarbonate"],
    )

    malts: List[dict] = []
    notes: List[str] = []
    mashed_kg = 0.0          # everything that is in the mash tun
    averaged_kg = 0.0        # the part with a distilled-water pH
    weighted_ph = 0.0
    acid_kg = 0.0
    for item in grist:
        weight = _non_negative(item.get("weight_kg"), "weight_kg")
        lovibond = to_lovibond(item.get("color") or 0, unit)
        name = item.get("name")
        kind = item.get("kind") or classify_malt(name, lovibond, item.get("type"))
        di_ph = malt_distilled_water_ph(kind, lovibond)
        malts.append(
            {
                "name": name,
                "weight_kg": weight,
                "kind": kind,
                "colour_lovibond": lovibond,
                "distilled_water_ph": di_ph,
            }
        )
        if kind == "non_malt" or weight == 0:
            continue
        mashed_kg += weight
        if kind == "acidulated":
            acid_kg += weight
            continue
        averaged_kg += weight
        weighted_ph += weight * di_ph

    if averaged_kg <= 0:
        raise ValueError(
            "The grain bill needs at least one malt with a weight (sugars, "
            "extracts and acidulated malt alone do not make a mash)."
        )

    if mash_water_l is None:
        thickness = DEFAULT_MASH_THICKNESS_L_PER_KG
        notes.append(
            "No mash water volume given: a mash thickness of "
            f"{DEFAULT_MASH_THICKNESS_L_PER_KG:g} L/kg is assumed."
        )
    else:
        water = _non_negative(mash_water_l, "mash_water_l")
        if water == 0:
            raise ValueError("mash_water_l must be greater than zero.")
        thickness = water / mashed_kg
    low, high = _MEASURED_THICKNESS_L_PER_KG
    if not low <= thickness <= high:
        notes.append(
            f"Mash thickness {thickness:.1f} L/kg is outside the "
            f"{low:g}-{high:g} L/kg the model was measured at; the water's "
            "effect is extrapolated."
        )

    grist_ph = weighted_ph / averaged_kg
    acid_percent = 100.0 * acid_kg / mashed_kg
    if acid_percent:
        grist_ph -= _ACID_MALT_PH_PER_PERCENT * acid_percent
        notes.append(
            f"Acidulated malt is {acid_percent:.1f} % of the grist, counted "
            "as 0.1 pH per 1 %."
        )
        if acid_percent > 5.0:
            notes.append(
                "That rule of thumb is for a few percent of acidulated malt; "
                "above 5 % it overstates the drop."
            )

    dark_kg = sum(
        m["weight_kg"] for m in malts if m["kind"] in ("crystal", "roast")
    )
    if dark_kg / mashed_kg > 0.25:
        notes.append(
            "More than a quarter of the grist is crystal or roasted malt, "
            "where this model is least accurate."
        )

    estimated_ph = grist_ph + ra_ph_slope(thickness) * ra_meq

    return {
        "residual_alkalinity": ra_meq * _EQ_CACO3,
        "residual_alkalinity_meq_l": ra_meq,
        "grist_ph": grist_ph,
        "mash_thickness_l_per_kg": thickness,
        "estimated_ph": estimated_ph,
        "ph_target": target,
        "ph_difference": estimated_ph - target,
        "uncertainty_ph": TYPICAL_UNCERTAINTY_PH,
        "malts": malts,
        "notes": notes,
    }
