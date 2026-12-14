"""
Brewing calculation utilities.

This module implements a minimal set of formulas that are useful when
estimating beer characteristics during recipe design.  Each function
performs light validation and raises ValueError when the provided inputs
are outside of reasonable brewing ranges.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from typing import Any, Optional, Union

from modules.colour import (  # noqa: F401  (re-exported, see __all__)
    EBC_PER_SRM,
    LOVIBOND_OFFSET,
    LOVIBOND_SLOPE,
    MOREY_COEFFICIENT,
    MOREY_EXPONENT,
    calculate_srm_morey,
    ebc_to_srm,
    srm_to_ebc,
)
from modules.unit_conversions import ZERO_CELSIUS_IN_KELVIN, sg_to_plato


Number = Union[int, float]

__all__ = [
    "calculate_abv",
    "calculate_attenuation",
    "tinseth_bigness",
    "tinseth_utilization",
    "calculate_ibu_tinseth",
    "hop_stand_relative_utilisation",
    "hop_use_kind",
    "hop_form_factor",
    "hop_utilisation",
    "hop_addition_ibu",
    "recipe_ibu",
    "HOP_STAND_DEFAULT_TEMP_C",
    "PELLET_UTILISATION_FACTOR",
    "calculate_srm_morey",
    "srm_to_ebc",
    "ebc_to_srm",
    "calculate_strike_water",
    "residual_co2_volumes",
    "calculate_priming_sugar",
    "co2_volumes_from_priming",
    "calculate_yeast_starter",
    "calculate_dilution",
    "calculate_carbonation",
    "co2_volumes_from_pressure",
    "ABV_FACTOR",
    "PSI_TO_BAR",
    "EBC_PER_SRM",
    "LOVIBOND_SLOPE",
    "LOVIBOND_OFFSET",
    "MOREY_COEFFICIENT",
    "MOREY_EXPONENT",
    "DEFAULT_CELLS_PER_PACKAGE",
]


# --------------------------------------------------------------------------- #
# Units
#
# Every function in this module takes and returns litres, kilograms, grams and
# degrees Celsius, because that is what HoppyBrew stores and what the brewer
# reads off his kit. Several of the published formulas are stated in US units,
# and those convert **inside the formula**, at the boundary, with the constants
# below -- the same discipline the carbonation block applies to Fahrenheit.
#
# The conversions are the exact SI definitions: 1 lb = 0.45359237 kg exactly,
# 1 US gallon = 3.785411784 L exactly, 1 oz = 28.349523125 g exactly.
# --------------------------------------------------------------------------- #
POUNDS_PER_KILOGRAM = 1.0 / 0.45359237  # 2.2046226...
GALLONS_PER_LITRE = 1.0 / 3.785411784  # 0.2641720...
GRAMS_PER_OUNCE = 28.349523125

# 1 psi = 0.0689476 bar (6894.757 Pa). The one copy: the carbonation answer
# below and the fermentation plan's spunding pressures both convert with it.
PSI_TO_BAR = 0.0689476

# ABV % per point of apparent gravity drop: ``ABV = (OG - FG) * 131.25``, the
# standard homebrewing approximation. The one copy: ``calculate_abv`` and the
# as-brewed FG an ABV implies (``OG - ABV / ABV_FACTOR``) both use it.
ABV_FACTOR = 131.25


def _coerce_positive(value: Number, name: str, allow_zero: bool = False) -> float:
    """Convert a numeric input to float and validate positivity."""
    try:
        numeric_value = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric.") from exc

    if allow_zero:
        if numeric_value < 0:
            raise ValueError(f"{name} cannot be negative.")
    else:
        if numeric_value <= 0:
            raise ValueError(f"{name} must be greater than zero.")

    return numeric_value


def _coerce_temperature_in_range(
    value: Number, name: str, minimum: float, maximum: float
) -> float:
    """
    Convert a Celsius temperature to float and hold it to a stated range.

    Temperatures cannot go through :func:`_coerce_positive`: 0 C is an ordinary
    keg temperature and a cold crash is colder still. The range is the unit
    check -- a mash temperature of 152 is Fahrenheit that nobody converted, and
    saying so is more use than mashing at a number that cannot be Celsius.
    """
    try:
        numeric_value = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric.") from exc

    if not minimum <= numeric_value <= maximum:
        raise ValueError(
            f"{name} must be between {minimum} and {maximum} degrees "
            f"Celsius (got {numeric_value}). Note this is Celsius, not "
            f"Fahrenheit."
        )

    return numeric_value


# Mash temperatures, wide enough for an acid rest at one end and a mash-out at
# the other. 152 (Fahrenheit, unconverted) is outside it, which is the point.
_MIN_MASH_TEMP_C = 20.0
_MAX_MASH_TEMP_C = 90.0

# Grain temperature: a sack in a cold garage at one end, a hot summer kitchen
# at the other.
_MIN_GRAIN_TEMP_C = -10.0
_MAX_GRAIN_TEMP_C = 45.0


def calculate_abv(original_gravity: Number, final_gravity: Number) -> float:
    """
    Calculate Alcohol by Volume (ABV) from original and final gravity readings.

    Formula: ABV = (OG - FG) * 131.25 (``ABV_FACTOR``)
    """
    og = _coerce_positive(original_gravity, "original_gravity")
    fg = _coerce_positive(final_gravity, "final_gravity")

    if og <= fg:
        raise ValueError(
            "original_gravity must be greater than final_gravity.")

    return (og - fg) * ABV_FACTOR


def calculate_attenuation(original_gravity: Number, final_gravity: Number) -> float:
    """
    Calculate apparent attenuation percentage from original and final gravity readings.

    Formula: Attenuation = ((OG - FG) / (OG - 1.0)) * 100

    Args:
        original_gravity: Original gravity reading (e.g., 1.050)
        final_gravity: Final gravity reading (e.g., 1.010)

    Returns:
        Attenuation percentage (e.g., 80.0 for 80% attenuation)
    """
    og = _coerce_positive(original_gravity, "original_gravity")
    fg = _coerce_positive(final_gravity, "final_gravity")

    if og <= fg:
        raise ValueError(
            "original_gravity must be greater than final_gravity.")

    if og <= 1.0:
        raise ValueError("original_gravity must be greater than 1.0")

    attenuation = ((og - fg) / (og - 1.0)) * 100.0
    return max(attenuation, 0.0)


# --------------------------------------------------------------------------- #
# Bitterness: Tinseth, applied per hop use the way Brewfather applies it (#454)
#
# The recipes on live were designed in Brewfather and carry its IBU, and the
# owner's decision on #454 is that this app computes that same figure.
# Brewfather documents *what* it does but not every constant, so each rule
# below says where it comes from:
#
# - **Model.** Tinseth, Brewfather's default ("Brewfather uses the Tinseth
#   model by default", docs.brewfather.app, "Boil, Hop Utilization &
#   Whirlpool").
# - **Volume.** The batch volume: Tinseth's concentration term is alpha acid
#   per litre of finished beer. Until #454 the recipe metrics divided by the
#   pre-boil volume, which put every boil-only recipe 20-44 % low.
# - **Gravity.** The recipe OG. On #454's three boil-only 50 L recipes, batch
#   volume + OG + the pellet factor below land within 1 % of Brewfather's
#   stored IBU (2: 47.0 vs 46.7, 24: 30.8 vs 31.1, 32: 64.1 vs 64.4).
# - **Hop form.** Pellets x 1.10: "Pellets achieve ~10% higher utilization
#   than whole cones" (docs.brewfather.app, "Ingredients Deep Dive"). Cryo is a
#   pellet ("Yakima Chief Hops enhanced hop pellets", the "Hops" inventory
#   page). Whole, plug, extract and an unknown form take Tinseth as published.
# - **Hop stand.** Brewfather treats the Aroma use as a hop stand ("Hops with
#   the 'Aroma' use type are treated as hopstand additions", "Recipe Designer")
#   and gives it "a temperature-adjusted utilization model" ("Boil, Hop
#   Utilization & Whirlpool") without publishing it. The documented common
#   one is used: Hosom's fit to Malowicki's isomerisation kinetics,
#   ``U_rel(T) = 2.39e11 x e^(-9773 / T)``, T in kelvin (J. P. Hosom, "An
#   Analysis of Sub-Boiling Hop Utilization", alchemyoverlord blog), 1.0 at a
#   boil and 0.229 at 80 C -- the 0.23-0.26 that #454 measured on the
#   all-hop-stand recipes. A stand addition gets ``U_rel x Tinseth(minutes)``.
# - **Hop-stand temperature.** Not stored (Brewfather's per-hop temperature is
#   not imported), so every stand is taken at 80 C, ``HOP_STAND_DEFAULT_TEMP_C``:
#   the temperature Brewfather's own docs show ("hopstand @ 80 C", "Recipe
#   Designer") and the one the all-hop-stand recipes imply. Brewfather does not
#   document the default of its equipment profile's "Hopstand Temperature".
# - **Boil hops during a stand.** Brewfather's aroma hop utilisation "is also
#   used as a factor to calculate increased IBU from boil hops when you have a
#   hopstand" ("Setting up your equipment profile"), again without a formula.
#   Here a boil addition keeps isomerising through the stand at the stand's
#   relative rate, ``U(t) + U_rel x (U(t + stand) - U(t))``, and the stand
#   lasts as long as the longest stand addition in the recipe.
# - **First wort.** A boil addition for its own time (the boil time when the
#   row has none). Brewfather documents no first-wort bonus; none is added.
# - **Mash and dry hop.** No bitterness: dry hopping "does not create classic
#   isomerized bitterness" ("Boil, Hop Utilization & Whirlpool"), and
#   Brewfather documents nothing for mash hops. Neither counted before #454.
# --------------------------------------------------------------------------- #

# Tinseth's constants, the one copy (``test_shared_constants`` holds that):
#   bigness = 1.65 x 0.000125 ^ (SG - 1)
#   time    = (1 - e^(-0.04 x minutes)) / 4.15
TINSETH_BIGNESS_SCALE = 1.65
TINSETH_BIGNESS_BASE = 0.000125
TINSETH_TIME_RATE = 0.04
TINSETH_TIME_DIVISOR = 4.15

PELLET_UTILISATION_FACTOR = 1.10
_PELLET_FORMS = frozenset({"pellet", "pellets", "cryo"})

HOP_STAND_DEFAULT_TEMP_C = 80.0
# Hosom's Arrhenius fit, U_rel(T) = 2.39e11 x e^(-9773 / T), T in kelvin.
_HOP_STAND_RATE_SCALE = 2.39e11
_HOP_STAND_RATE_KELVIN = 9773.0

# What a hop's ``use`` means for bitterness (``hop_use_kind``).
HOP_USE_BOIL = "boil"
HOP_USE_FIRST_WORT = "first wort"
HOP_USE_HOP_STAND = "hop stand"


def tinseth_bigness(gravity: Number) -> float:
    """Tinseth's bigness factor, ``1.65 x 0.000125 ^ (SG - 1)``.

    Its own function because the as-brewed figures move a recipe's IBU by the
    ratio of two of these (a different OG than planned), and that ratio has to
    come from the same constants as the IBU it moves.
    """
    wort_gravity = _coerce_positive(gravity, "gravity")
    return TINSETH_BIGNESS_SCALE * math.pow(
        TINSETH_BIGNESS_BASE, wort_gravity - 1.0
    )


def tinseth_utilization(gravity: Number, boil_time_min: Number) -> float:
    """
    Tinseth's hop utilization: the fraction of alpha acid that isomerises.

        U = bigness factor * boil time factor
        bigness    = 1.65 * 0.000125^(SG - 1)
        time       = (1 - e^(-0.04 * t)) / 4.15

    Glenn Tinseth, "Hop Utilization"
    (http://realbeer.com/hops/research.html), as reproduced in John Palmer,
    "How to Brew", chapter 5, "Hop Bitterness and Flavor".

    Shared so the IBU calculation and the hop-schedule endpoint -- which used
    to carry its own copy, with ``2.71828 **`` in place of ``exp`` -- cannot
    report a utilization and an IBU that disagree.
    """
    bigness_factor = tinseth_bigness(gravity)
    boil_minutes = _coerce_positive(
        boil_time_min, "boil_time_min", allow_zero=True)
    time_factor = (
        1 - math.exp(-TINSETH_TIME_RATE * boil_minutes)
    ) / TINSETH_TIME_DIVISOR
    return bigness_factor * time_factor


def hop_stand_relative_utilisation(
    temp_c: Number = HOP_STAND_DEFAULT_TEMP_C,
) -> float:
    """How fast alpha acid isomerises at ``temp_c``, relative to a boil.

    ``2.39e11 x e^(-9773 / T)``, T in kelvin (see the section note): 0.10 at
    70 C, 0.23 at 80 C, 0.49 at 90 C. Held to 1.0 at the top, where the fit
    gives 1.01 at 100 C: a hop stand is not more than a boil.
    """
    celsius = _coerce_temperature_in_range(temp_c, "hop_stand_temp_c", 0.0, 100.0)
    kelvin = celsius + ZERO_CELSIUS_IN_KELVIN
    relative = _HOP_STAND_RATE_SCALE * math.exp(-_HOP_STAND_RATE_KELVIN / kelvin)
    return min(relative, 1.0)


def hop_use_kind(use: Optional[str]) -> Optional[str]:
    """What a hop row's ``use`` means for bitterness; ``None`` adds none.

    ``HOP_USE_BOIL``, ``HOP_USE_FIRST_WORT`` or ``HOP_USE_HOP_STAND`` (Aroma,
    Whirlpool, Hopstand, Flameout -- the words the brew-day page reads as the
    whirlpool, ``composables/brewDay.ts``). Dry hop, mash and anything else:
    ``None``.
    """
    text = (use or "").strip().lower()
    if not text or "dry" in text or "mash" in text:
        return None
    if "first wort" in text or text == "fwh":
        return HOP_USE_FIRST_WORT
    if any(
        word in text
        for word in ("aroma", "whirlpool", "hopstand", "hop stand", "flame")
    ):
        return HOP_USE_HOP_STAND
    if "boil" in text:
        return HOP_USE_BOIL
    return None


def hop_form_factor(form: Optional[str]) -> float:
    """``PELLET_UTILISATION_FACTOR`` for a pellet (or Cryo), else 1.0."""
    text = (form or "").strip().lower()
    return PELLET_UTILISATION_FACTOR if text in _PELLET_FORMS else 1.0


def hop_utilisation(
    gravity: Number,
    minutes: Number,
    *,
    use: Optional[str] = HOP_USE_BOIL,
    form: Optional[str] = None,
    hop_stand_minutes: Number = 0,
    hop_stand_temp_c: Number = HOP_STAND_DEFAULT_TEMP_C,
) -> float:
    """The decimal utilisation of one addition, per the section note.

    ``minutes`` is the addition's own time: boil minutes for a boil or
    first-wort addition, stand minutes for a hop stand. ``hop_stand_minutes``
    is how long the recipe's stand lasts, which keeps a boil addition
    isomerising after flame-out. A use that adds no bitterness is 0.
    """
    kind = hop_use_kind(use)
    if kind is None:
        _coerce_positive(gravity, "gravity")
        return 0.0
    own_minutes = _coerce_positive(minutes, "minutes", allow_zero=True)
    stand_minutes = _coerce_positive(
        hop_stand_minutes, "hop_stand_minutes", allow_zero=True)
    relative = hop_stand_relative_utilisation(hop_stand_temp_c)

    if kind == HOP_USE_HOP_STAND:
        utilisation = relative * tinseth_utilization(gravity, own_minutes)
    else:
        utilisation = tinseth_utilization(gravity, own_minutes)
        if stand_minutes > 0:
            utilisation += relative * (
                tinseth_utilization(gravity, own_minutes + stand_minutes)
                - utilisation
            )
    return utilisation * hop_form_factor(form)


def hop_addition_ibu(
    alpha_acid: Number,
    weight_g: Number,
    minutes: Number,
    batch_size_l: Number,
    gravity: Number,
    *,
    use: Optional[str] = HOP_USE_BOIL,
    form: Optional[str] = None,
    hop_stand_minutes: Number = 0,
    hop_stand_temp_c: Number = HOP_STAND_DEFAULT_TEMP_C,
) -> float:
    """The IBU of one hop addition: ``U x alpha mg / litre``.

    ``U`` is :func:`hop_utilisation`; the keyword arguments are its. With the
    defaults (a boil addition, no form, no stand) this is Tinseth as
    published, which is what ``calculate_ibu_tinseth`` and the IBU calculator
    answer.
    """
    aa_percent = _coerce_positive(alpha_acid, "alpha_acid", allow_zero=True)
    hop_weight = _coerce_positive(weight_g, "weight_g", allow_zero=True)
    volume = _coerce_positive(batch_size_l, "batch_size_l")
    utilisation = hop_utilisation(
        gravity,
        minutes,
        use=use,
        form=form,
        hop_stand_minutes=hop_stand_minutes,
        hop_stand_temp_c=hop_stand_temp_c,
    )
    return max(aa_percent / 100.0 * hop_weight * 1000.0 * utilisation / volume, 0.0)


def calculate_ibu_tinseth(
    alpha_acid: Number,
    weight_g: Number,
    boil_time_min: Number,
    batch_size_l: Number,
    gravity: Number,
) -> float:
    """
    Estimate International Bitterness Units (IBU) using the Tinseth model.

    An IBU *is* a milligram of isomerised alpha acid per litre, so grams and
    litres are the model's native units and the only conversion needed is the
    1000 milligrams in a gram:

        IBU = U * (alpha_fraction * grams * 1000) / litres

    Palmer, "How to Brew", chapter 5: "IBUs = decimal alpha acid utilization x
    mg/l of added alpha acids", with the US form of the second factor given as
    ``(decimal AA x oz x 7490) / gallons``. That 7490 is this same 1000 carried
    through the unit conversion -- 1000 * 28.349523 / 3.785412 = 7489.15 -- so
    the metric form here and the imperial form this function used until T12
    agree to 0.01 % on the same brew.

    One boil addition, no hop form: :func:`hop_addition_ibu` with its
    defaults. A whole recipe goes through :func:`recipe_ibu`.

    Args:
        alpha_acid: Hop alpha acid percentage (e.g., 12.0 for 12% AA).
        weight_g: Hop weight in grams.
        boil_time_min: Boil time for the hop addition in minutes.
        batch_size_l: Batch size in litres.
        gravity: Specific gravity of the wort.
    """
    return hop_addition_ibu(
        alpha_acid, weight_g, boil_time_min, batch_size_l, gravity)


def _field(addition: Any, name: str) -> Any:
    """``addition.name`` or ``addition[name]``: ORM rows, schemas or dicts."""
    if isinstance(addition, Mapping):
        return addition.get(name)
    return getattr(addition, name, None)


def recipe_ibu(
    hops: Iterable[Any],
    gravity: Number,
    batch_size_l: Number,
    *,
    boil_time_min: Optional[Number] = None,
    hop_stand_temp_c: Number = HOP_STAND_DEFAULT_TEMP_C,
) -> Optional[float]:
    """A recipe's IBU: every addition over the batch volume at the OG.

    Each hop is anything with ``alpha``, ``amount`` (grams), ``time``
    (minutes), ``use`` and ``form`` -- a recipe hop row, its schema or a dict.
    The stand lasts as long as the longest hop-stand addition. A row whose
    numbers are missing or refused is skipped, as a bad row always was.

    ``None`` when no addition adds bitterness (no hops, only dry hops, ...),
    so "not computed" stays distinguishable from a computed zero.
    """
    rows = list(hops or [])
    stand_minutes = 0.0
    for hop in rows:
        if hop_use_kind(_field(hop, "use")) == HOP_USE_HOP_STAND:
            try:
                stand_minutes = max(stand_minutes, float(_field(hop, "time") or 0))
            except (TypeError, ValueError):
                continue

    total = 0.0
    bittering = 0
    for hop in rows:
        use = _field(hop, "use")
        kind = hop_use_kind(use)
        alpha = _field(hop, "alpha")
        amount = _field(hop, "amount")
        if kind is None or alpha is None or amount is None:
            continue
        minutes = _field(hop, "time") or 0
        if kind == HOP_USE_FIRST_WORT and not minutes:
            minutes = boil_time_min or 0
        try:
            ibu = hop_addition_ibu(
                alpha,
                amount,
                minutes,
                batch_size_l,
                gravity,
                use=use,
                form=_field(hop, "form"),
                hop_stand_minutes=stand_minutes,
                hop_stand_temp_c=hop_stand_temp_c,
            )
        except ValueError:
            # Bad or out-of-range data for this hop: skip it.
            continue
        if ibu > 0:
            total += ibu
            bittering += 1
    return total if bittering else None


# Colour -- Morey and every EBC / SRM / Lovibond conversion -- lives in
# ``modules.colour`` (GitHub #427). The names are re-exported here because this
# module is where callers have always found them; there is no second copy.
# The constants are re-exported beside ``ABV_FACTOR`` and ``PSI_TO_BAR`` for
# the same reason; they are defined in ``modules.colour``, which this module
# imports from (the other way round would be a cycle).
# ``calculate_ebc_from_fermentables`` is gone: it had no caller and converted
# EBC to Lovibond as ``(EBC + 0.76) / 1.97``, which is neither standard
# relation. ``colour.grist_colour_srm`` is what replaces it.


# The grain-to-water heat ratio in the infusion equation, for a ratio given in
# **litres per kilogram**.
#
#   Palmer, "How to Brew", "Strike Water Temperature":
#       Tw = (0.2 / R) * (T2 - T1) + T2,  R in quarts per pound
#
# where the 0.2 is malt's specific heat (about 0.4 BTU/lb/F) divided by the
# 2.086 lb of water in a US quart. Converting R to litres per kilogram folds
# that quart out again: 0.2 * 2.0864 = 0.4173, which is just malt's specific
# heat relative to water, as it should be in a unit system where a litre of
# water weighs a kilogram.
#
# 0.41 is the figure the published metric calculators use, and the figure
# ``useCalculators.ts`` and the Tools tab have been using all along. It sits
# 0.13 C below the exact conversion of Palmer's constant at his own worked
# example -- a tenth of a degree, well inside any mash thermometer -- and
# keeping it means the backend and the frontend return the same number.
#
# Until T12 this constant was applied to a ratio in **quarts per pound**, which
# is the metric coefficient in an imperial formula: 2.09 times too much
# overshoot. Palmer's worked example (10 lb at 70 F, 152 F target, 1.25 qt/lb)
# answers 165 F; this module returned 178.9 F, 7.7 C too hot. Moving the
# function to litres and Celsius is what makes 0.41 correct.
_GRAIN_HEAT_RATIO_L_PER_KG = 0.41


def calculate_strike_water(
    grain_weight_kg: Number,
    mash_temp_c: Number,
    grain_temp_c: Number,
    water_to_grain_ratio: Number = 3.0,
) -> dict:
    """
    Calculate strike water temperature and volume for mashing.

        volume = grain weight * ratio
        strike temperature = target + (0.41 / ratio) * (target - grain)

    Breaking change in T12 (GitHub #401): every argument and both results
    changed unit, and the names changed with them, so a call in the old shape
    fails rather than reading 67 Fahrenheit as 67 Celsius. ``water_to_grain_ratio``
    keeps its name but is now **litres per kilogram** (default 3.0, a normal
    single-infusion mash) where it was quarts per pound (default 1.25).

    Args:
        grain_weight_kg: Weight of grain in kilograms.
        mash_temp_c: Target mash temperature in degrees Celsius.
        grain_temp_c: Current grain temperature in degrees Celsius.
        water_to_grain_ratio: Water to grain ratio in litres per kilogram.

    Returns:
        Dictionary with 'volume_l' and 'temperature_c' keys.
    """
    grain_weight = _coerce_positive(grain_weight_kg, "grain_weight_kg")
    target_temp = _coerce_temperature_in_range(
        mash_temp_c, "mash_temp_c", _MIN_MASH_TEMP_C, _MAX_MASH_TEMP_C
    )
    grain_temp = _coerce_temperature_in_range(
        grain_temp_c, "grain_temp_c", _MIN_GRAIN_TEMP_C, _MAX_GRAIN_TEMP_C
    )
    ratio = _coerce_positive(water_to_grain_ratio, "water_to_grain_ratio")

    # A litre of water weighs a kilogram, so the ratio doubles as the mass
    # ratio the heat balance needs and as the volume to collect.
    water_volume = grain_weight * ratio

    temp_diff = target_temp - grain_temp
    strike_temp = target_temp + (_GRAIN_HEAT_RATIO_L_PER_KG / ratio) * temp_diff

    return {
        "volume_l": water_volume,
        "temperature_c": strike_temp,
    }


# --------------------------------------------------------------------------- #
# Carbonation: residual CO2, priming sugar, equilibrium pressure
#
# These five functions (two forward, two inverse, one shared residual term) are
# the single implementation of carbonation maths in HoppyBrew. The Tools
# "Priming" tab calls the first one over the API rather than keeping its own
# copy; before GitHub #397/#398 there were three implementations and three
# different wrong answers.
#
# Two conventions run through all of them:
#
#   * Inputs are **litres and degrees Celsius**, because that is what the app
#     and the brewer use. The published formulas below are in degrees
#     Fahrenheit, so each one converts at its own boundary. Feeding Celsius
#     into a Fahrenheit polynomial was the single most common defect in the
#     code this replaces.
#   * Residual CO2 belongs to **priming only**. Priming adds sugar on top of
#     the CO2 the beer already holds, so the residual is subtracted there.
#     Equilibrium pressure is the total pressure that holds the target in
#     solution, so subtracting the residual there double-counts it.
# --------------------------------------------------------------------------- #

# One "volume" of CO2 is one volume of gas at 0 C and 760 mm per volume of
# beer. The brewing convention is 1.96 g/L; the ideal-gas figure is
# 44.01 / 22.414 = 1.9635 g/L and CO2's real density at 0 C / 1 atm is
# 1.977 g/L, so 1.96 sits between them and is what the published priming
# tables are built on.
_CO2_GRAMS_PER_LITRE_PER_VOLUME = 1.96

_MW_CO2 = 44.01

# Sugar CO2 yields, grams of CO2 per gram of sugar.
#
# Sucrose and dextrose monohydrate are pure stoichiometry and hold to the gram:
#   sucrose, C12H22O11, MW 342.30, ferments to 4 CO2
#   dextrose monohydrate, C6H12O6.H2O, MW 198.17, ferments to 2 CO2
# The monohydrate's water is why corn sugar needs *more* grams than table
# sugar, not fewer -- the opposite of what this module asserted before #398.
_YIELD_SUCROSE = 4 * _MW_CO2 / 342.30            # 0.5143 g CO2 per g
_YIELD_DEXTROSE_MONOHYDRATE = 2 * _MW_CO2 / 198.17   # 0.4442 g CO2 per g

# DME's fermentable fraction is maltose-dominated. Maltose (MW 342.30, 4 CO2)
# has the same CO2 yield per gram as sucrose, so the only open number is how
# much of the extract ferments.
#
#   John Palmer, "Sweetness: Brewing Sugars & How To Use Them", Brew Your Own,
#   https://byo.com/articles/sweetness-brewing-sugars-how-to-use-them/ :
#   "Malt extract typically has a significant proportion of unfermentable
#   sugars, varying from 60-85%, depending on brand and yeast strain. A typical
#   fermentability for extract is probably about 75%."
#
# 75 % is a default, not a constant. Palmer's own 60-85 % range spans 4.48 to
# 6.35 g/L/vol, and Brewer's Friend's priming calculator uses 68 %, which
# gives 5.60. Anyone priming with DME to a tight target should weigh the
# result, not trust this to the gram.
_DME_FERMENTABILITY = 0.75
_YIELD_DME = _DME_FERMENTABILITY * _YIELD_SUCROSE

# Honey is pinned to Palmer's published priming equivalence in the same
# article, which works it out explicitly:
#
#   "(4 oz)(90%)(100%) = (X)(82%)(95%) ... it equals 4.62 oz. (131 g). So,
#   priming with 4.62 oz. (131 g) of honey should give carbonation equal to
#   priming with 4 oz. (113 g) of corn sugar."
#
# That is a ratio of 4.62 / 4.00 = 1.155 grams of honey per gram of corn
# sugar. Running honey's composition through the stoichiometry independently
# (82 % carbohydrate, 95 % of it fermentable, as a monosaccharide) gives 5.15
# against the 5.10 below -- a 1 % spread, which is honey.
_HONEY_GRAMS_PER_GRAM_CORN = 4.62 / 4.00


def _grams_per_litre_per_volume(co2_yield: float) -> float:
    """Grams of sugar needed per litre of beer per volume of CO2 added."""
    return _CO2_GRAMS_PER_LITRE_PER_VOLUME / co2_yield


# Grams of sugar per litre of beer per volume of CO2 *added*. Ordering is
# table < corn < dme ~ honey: sucrose is the most concentrated source of CO2
# per gram, so it always takes the fewest grams.
PRIMING_SUGAR_FACTORS = {
    # 3.811 -- table sugar (sucrose)
    "table": _grams_per_litre_per_volume(_YIELD_SUCROSE),
    # 4.413 -- corn sugar (dextrose monohydrate)
    "corn": _grams_per_litre_per_volume(_YIELD_DEXTROSE_MONOHYDRATE),
    # 5.081 -- dry malt extract
    "dme": _grams_per_litre_per_volume(_YIELD_DME),
    # 5.097 -- honey. Landing within 0.02 of DME is a coincidence of two
    # unrelated derivations, not a copy-paste.
    "honey": (
        _grams_per_litre_per_volume(_YIELD_DEXTROSE_MONOHYDRATE)
        * _HONEY_GRAMS_PER_GRAM_CORN
    ),
}

_GRAMS_PER_OUNCE = 28.3495

# Lowest and highest beer temperature these functions will accept. Wide enough
# for a cold crash at one end and a warm bottle-conditioning cupboard at the
# other; anything outside is a unit mix-up, which is exactly the class of bug
# #397 and #398 were.
_MIN_TEMP_C = -10.0
_MAX_TEMP_C = 50.0


def _coerce_temperature_c(value: Number, name: str) -> float:
    """
    Convert a Celsius *beer* temperature to float and validate its range.

    Separate from _coerce_positive because 0 C is a perfectly ordinary keg
    temperature and negative temperatures are ordinary during a cold crash.
    """
    return _coerce_temperature_in_range(value, name, _MIN_TEMP_C, _MAX_TEMP_C)


def _celsius_to_fahrenheit(temp_c: float) -> float:
    return temp_c * 9.0 / 5.0 + 32.0


def residual_co2_volumes(temp_c: Number) -> float:
    """
    CO2 already dissolved in the beer at a given temperature.

    This is the CO2 fermentation left behind, set by the *highest* temperature
    the beer has seen since fermentation finished -- warm beer holds less, and
    what came out of solution is gone.

        V_residual = 3.0378 - 0.050062*T + 0.00026555*T^2,  T in degrees F

    John Palmer, "How to Brew", chapter on priming and bottling; the ProMash
    residual-CO2 formula. Reference points: 1.483 volumes at 39.2 F (4 C) and
    0.861 volumes at 68 F (20 C), against ~1.46-1.48 and ~0.86 in the
    published tables.

    **The polynomial takes Fahrenheit.** Feeding it Celsius returns about 2.14
    volumes at 20 C instead of 0.861, which is what made the Tools priming tab
    return a fifth of the right answer (#398).

    Args:
        temp_c: Beer temperature in degrees Celsius.

    Returns:
        Volumes of CO2 already in solution.
    """
    temp_f = _celsius_to_fahrenheit(_coerce_temperature_c(temp_c, "temp_c"))
    return 3.0378 - (0.050062 * temp_f) + (0.00026555 * temp_f * temp_f)


def calculate_priming_sugar(
    volume_l: Number,
    carbonation_level: Number,
    temp_c: Number,
    sugar_type: str = "table",
) -> dict:
    """
    Calculate priming sugar needed for bottle conditioning.

        CO2 to add (g) = (V_target - V_residual) * 1.96 * litres
        sugar (g)      = that, divided by the sugar's CO2 yield per gram

    Worked reference case, 19 L at 2.4 volumes from beer last at 20 C:
    residual 0.861 volumes, so 1.539 volumes to add, 57.3 g of CO2, therefore
    111 g of table sugar or 129 g of corn sugar. The 129 g matches the
    textbook rule of thumb of about 4.5 oz of corn sugar for 5 gallons.

    If the beer already holds more CO2 than the target -- a target below about
    1.5 volumes on beer that has stayed cold -- there is no sugar to add and
    this returns 0 grams. ``residual_co2_volumes`` in the result is what lets
    a caller say *why* rather than just showing a zero.

    Args:
        volume_l: Beer volume in litres.
        carbonation_level: Target CO2 volumes (typically 2.0-2.8).
        temp_c: Highest temperature in Celsius the beer has reached since
            fermentation finished -- usually just the current beer
            temperature.
        sugar_type: One of "table", "corn", "dme", "honey".

    Returns:
        Dictionary with 'grams', 'oz', 'residual_co2_volumes' and
        'co2_volumes_to_add' keys.
    """
    volume_liters = _coerce_positive(volume_l, "volume_l")
    co2_target = _coerce_positive(carbonation_level, "carbonation_level")
    residual = residual_co2_volumes(temp_c)

    if sugar_type not in PRIMING_SUGAR_FACTORS:
        raise ValueError(
            f"sugar_type must be one of {list(PRIMING_SUGAR_FACTORS.keys())}")

    volumes_to_add = max(0.0, co2_target - residual)
    total_grams = volumes_to_add * \
        PRIMING_SUGAR_FACTORS[sugar_type] * volume_liters

    return {
        "grams": total_grams,
        "oz": total_grams / _GRAMS_PER_OUNCE,
        "residual_co2_volumes": residual,
        "co2_volumes_to_add": volumes_to_add,
    }


def co2_volumes_from_priming(
    volume_l: Number,
    sugar_g: Number,
    temp_c: Number,
    sugar_type: str = "table",
) -> float:
    """
    The inverse of :func:`calculate_priming_sugar`: what the brewer got.

    Given the sugar actually added, the volume it went into and the beer
    temperature at the time, return the volumes of CO2 the batch ends up with.
    Packaging records what was done; this turns that into the number a brewer
    reads.

        V = V_residual(temp) + sugar_g / (factor * litres)

    Args:
        volume_l: Beer volume in litres at packaging.
        sugar_g: Priming sugar added, in grams.
        temp_c: Beer temperature in Celsius when it was primed.
        sugar_type: One of "table", "corn", "dme", "honey".

    Returns:
        Total volumes of CO2 in the packaged beer.
    """
    volume_liters = _coerce_positive(volume_l, "volume_l")
    grams = _coerce_positive(sugar_g, "sugar_g", allow_zero=True)
    residual = residual_co2_volumes(temp_c)

    if sugar_type not in PRIMING_SUGAR_FACTORS:
        raise ValueError(
            f"sugar_type must be one of {list(PRIMING_SUGAR_FACTORS.keys())}")

    added = grams / (PRIMING_SUGAR_FACTORS[sugar_type] * volume_liters)
    return residual + added


# Pitch rates in million cells per millilitre per degree Plato. 0.75 for ales
# and 1.5 for lagers are the standard rates in Chris White and Jamil
# Zainasheff, "Yeast: The Practical Guide to Beer Fermentation" (Brewers
# Publications, 2010); high-gravity worts are pitched at the lager rate.
DEFAULT_PITCH_RATE = 0.75

# A starter grows about 100 billion cells per litre (10 mL per billion), and
# one smaller than a litre is not worth the flask. See calculate_yeast_starter.
_STARTER_ML_PER_BILLION = 10
_MIN_STARTER_ML = 1000

# Viable cells in a fresh package, in billions: a liquid pitch (vial or pouch).
# The recipe page's pitch dialog also offers 200 billion packs; it sends that
# size rather than working the starter out itself.
DEFAULT_CELLS_PER_PACKAGE = 100


def calculate_yeast_starter(
    og: Number,
    volume_l: Number,
    yeast_age_months: Number,
    target_cell_count: Number = None,
    pitch_rate: Number = DEFAULT_PITCH_RATE,
    cells_per_package: Number = DEFAULT_CELLS_PER_PACKAGE,
) -> dict:
    """
    Calculate yeast starter requirements.

    The default pitch rate is 0.75 million cells per mL per degree Plato, the
    standard ale rate in Chris White and Jamil Zainasheff, "Yeast: The
    Practical Guide to Beer Fermentation" (Brewers Publications, 2010). In
    litres that is exactly ``0.75 * litres * degP`` billion cells, which is
    what this computes; until T12 it multiplied gallons by 3.78541 first.

    The answer gives the brewer two ways to reach that count:

    - ``packages``: how many packages to pitch straight, with no starter.
    - ``starter_size_ml``: the starter that grows **one** package up to the
      count instead. It grows the cells one package is short of the count at
      1 L of starter per 100 billion new cells (10 mL per billion), with
      1 L as the smallest starter worth making, and is 0 when one package
      already holds enough. The 1 L per 100 billion is this module's long-
      standing rule of thumb for a stirred or shaken starter; it is linear,
      where real growth falls off as the inoculation rate rises, so read it as
      a starting point, not a cell count.

    Until #542 the starter was the cells left over after ``packages``
    packages, which is never positive because ``packages`` is rounded up, so
    every answer was the 1000 mL floor.

    A package holds ``cells_per_package`` billion cells when fresh (100 by
    default, a liquid vial or pouch) and loses 20 % of that a month, down to a
    floor of 20 %. The age applies to whatever size the package is, so a
    200 billion pack two months old holds 120 billion.

    Args:
        og: Target original gravity.
        volume_l: Batch volume in litres.
        yeast_age_months: Age of yeast in months (0 = fresh).
        target_cell_count: Target cell count in billions (optional, calculated if not provided).
        pitch_rate: Million cells per mL per degree Plato (0.75 ale, 1.5
            lager or high gravity). Ignored when ``target_cell_count`` is given.
        cells_per_package: Viable cells in one fresh package, in billions
            (default 100). Sets both ``packages`` and ``starter_size_ml``.

    Returns:
        Dictionary with 'cells_needed_billions', 'packages',
        'starter_size_ml' and 'gravity_plato' keys. The last is the degrees
        Plato the cell count was worked out from, so a page showing both
        cannot show a Plato the count does not follow from. It is the
        standard Plato/SG relation (``unit_conversions.sg_to_plato``), the
        one the iSpindel readings use; before #542 it was gravity points / 4,
        which reads 15.0 P for 1.060 where the table says 14.7.
    """
    gravity = _coerce_positive(og, "og")
    volume_liters = _coerce_positive(volume_l, "volume_l")
    age_months = _coerce_positive(
        yeast_age_months, "yeast_age_months", allow_zero=True)
    fresh_package = _coerce_positive(cells_per_package, "cells_per_package")

    if gravity <= 1.0:
        raise ValueError("og must be greater than 1.0")

    gravity_plato = sg_to_plato(gravity)

    # Calculate cells needed (default pitch rate: 0.75M cells/mL/°P for ales)
    if target_cell_count is None:
        rate = _coerce_positive(pitch_rate, "pitch_rate")
        # 0.75 M/mL * 1000 mL/L = 750 M/L = 0.75 billion per litre per degP.
        cells_needed = rate * volume_liters * gravity_plato
    else:
        cells_needed = _coerce_positive(target_cell_count, "target_cell_count")

    # Viable cells per package, in billions: the fresh count less ~20 % a month.
    viability = max(0.2, 1.0 - (age_months * 0.2))
    viable_per_package = fresh_package * viability

    # Packages to pitch with no starter.
    packages_needed = math.ceil(cells_needed / viable_per_package)

    # Or one package and a starter that grows the rest.
    shortfall = cells_needed - viable_per_package
    if shortfall > 0:
        starter_size = max(
            _MIN_STARTER_ML, math.ceil(shortfall * _STARTER_ML_PER_BILLION)
        )
    else:
        starter_size = 0

    return {
        "cells_needed_billions": cells_needed,
        "packages": packages_needed,
        "starter_size_ml": starter_size,
        "gravity_plato": gravity_plato,
    }


def calculate_dilution(
    current_og: Number,
    current_volume_l: Number,
    target_og: Number,
) -> dict:
    """
    Calculate water needed to dilute wort to target gravity.

    The dilution equation C1*V1 = C2*V2 on gravity points is unit-agnostic, so
    the only thing T12 changed here is which unit the volume is named in -- the
    arithmetic is identical and 20 L in gives litres out where 5 gal in gave
    gallons out.

    Args:
        current_og: Current original gravity.
        current_volume_l: Current volume in litres.
        target_og: Target original gravity.

    Returns:
        Dictionary with 'water_to_add_l' and 'final_volume_l' keys.
    """
    current_gravity = _coerce_positive(current_og, "current_og")
    current_volume = _coerce_positive(current_volume_l, "current_volume_l")
    target_gravity = _coerce_positive(target_og, "target_og")

    if target_gravity >= current_gravity:
        return {
            "water_to_add_l": 0.0,
            "final_volume_l": current_volume,
        }
    if target_gravity <= 1.0:
        # Water is 1.000: there are no gravity points left to dilute down to,
        # and the division below would be by zero.
        raise ValueError("target_og must be greater than 1.000.")

    # Calculate gravity points
    current_points = (current_gravity - 1) * 1000
    target_points = (target_gravity - 1) * 1000

    # Calculate final volume using dilution equation: C1*V1 = C2*V2
    final_volume = (current_points * current_volume) / target_points
    water_to_add = final_volume - current_volume

    return {
        "water_to_add_l": water_to_add,
        "final_volume_l": final_volume,
    }


# The equilibrium-pressure regression, split into its three coefficients so
# the forward and inverse functions cannot drift apart.
#
#   P = a(T) + b(T)*V - c*V^2
#   a(T) = -16.6999 - 0.0101059*T + 0.00116512*T^2
#   b(T) =   0.173354*T + 4.24267
#   c    =   0.0684226
#
# T in degrees Fahrenheit, V in volumes of CO2, P in psi **gauge**.
#
# This is the least-squares regression of the standard CO2-solubility-in-beer
# table, in the form circulated by ProMash and the calculators descended from
# it. The table is:
#
#   "Solubility of Carbon Dioxide in Beer - Pressure-Temperature
#   Relationships", results expressed as volumes CO2 (0 C, 760 mm) per volume
#   beer, conversion scale at specific gravity 1.015. Data taken from
#   "Methods of Analysis", American Society of Brewing Chemists, 5th edition,
#   1949; conversion scale published by Zahm & Nagel Co., Inc., Holland, NY.
#
# Until #397 this module shipped the regression **without its -c*V^2 term**.
# Measured against 88 cells of that chart (the 37, 38, 40, 45 and 50 F rows
# from 5 psi up), the truncated form reads high at every single cell, +0.07 to
# +0.73 psi; with the term restored the error straddles zero, -0.36 to +0.13
# psi, which is what a least-squares fit to that chart should do. The test
# suite holds both halves of that comparison.
_CARB_V2_COEFFICIENT = 0.0684226


def _carbonation_a(temp_f: float) -> float:
    return -16.6999 - 0.0101059 * temp_f + 0.00116512 * temp_f * temp_f


def _carbonation_b(temp_f: float) -> float:
    return 0.173354 * temp_f + 4.24267


def calculate_carbonation(
    temp_c: Number,
    co2_volumes: Number,
) -> dict:
    """
    Equilibrium pressure to hold a target carbonation at a temperature.

    This is the forced-carbonation question: set the regulator here and the
    beer settles at that many volumes. It is the *total* holding pressure, so
    unlike priming it does **not** subtract the CO2 already in solution --
    that CO2 is part of what the pressure is holding, and subtracting it
    double-counts. The old code both subtracted it and bailed out to 0 psi
    when the subtraction went negative, which it did for every normal cold-keg
    target: 38 F at 2.5 volumes, the most common force-carbonation question
    there is, returned 0 psi (#397).

    A negative result is meaningful and is returned as-is: it means the beer
    at that temperature already holds more than the target and will outgas,
    so the answer is to vent, not to apply pressure. No regulator can be set
    below zero, so a caller showing this to a brewer should say that rather
    than print a negative number.

    Args:
        temp_c: Beer temperature in degrees Celsius.
        co2_volumes: Target CO2 volumes.

    Returns:
        Dictionary with 'psi' (gauge) and 'bar' keys.
    """
    temperature_c = _coerce_temperature_c(temp_c, "temp_c")
    volumes = _coerce_positive(co2_volumes, "co2_volumes")
    temp_f = _celsius_to_fahrenheit(temperature_c)

    psi = (
        _carbonation_a(temp_f)
        + _carbonation_b(temp_f) * volumes
        - _CARB_V2_COEFFICIENT * volumes * volumes
    )

    return {
        "psi": psi,
        "bar": psi * PSI_TO_BAR,
    }


def co2_volumes_from_pressure(
    psi: Number,
    temp_c: Number,
) -> float:
    """
    The inverse of :func:`calculate_carbonation`: what the keg actually holds.

    With the V^2 term restored, inverting the regression is a quadratic root
    rather than a division. Rearranging P = a + b*V - c*V^2:

        c*V^2 - b*V + (P - a) = 0
        V = (b - sqrt(b^2 - 4*c*(P - a))) / (2*c)

    Take the **minus** root. The parabola's vertex sits at V = b / (2*c),
    which is 76 to 94 volumes at keg temperatures, so every carbonation level
    a brewer will ever ask about lies on the lower, monotonically increasing
    branch -- the minus root is the physical one, and the plus root is the
    mirror image on the far side of a vertex no beer reaches.

    Inverting the *truncated* fit instead, as (psi - a) / b, reads low at
    every cell of the ASBC chart, by 0.006 to 0.057 volumes.

    Args:
        psi: Gauge pressure on the keg.
        temp_c: Beer temperature in degrees Celsius.

    Returns:
        Volumes of CO2 the beer holds at equilibrium.
    """
    pressure = float(psi)
    temp_f = _celsius_to_fahrenheit(_coerce_temperature_c(temp_c, "temp_c"))

    a = _carbonation_a(temp_f)
    b = _carbonation_b(temp_f)
    discriminant = b * b - 4 * _CARB_V2_COEFFICIENT * (pressure - a)

    if discriminant < 0:
        # Only reachable far above any pressure a keg survives, where the
        # regression has no real root at all.
        raise ValueError(
            f"psi={pressure} is outside the range this fit can invert at "
            f"{temp_c} degrees Celsius."
        )

    return (b - math.sqrt(discriminant)) / (2 * _CARB_V2_COEFFICIENT)


# Mash pH and residual alkalinity live in ``modules.mash_ph`` (GitHub #429).
# ``calculate_water_chemistry`` used to be here: a fixed 5.8 shifted by RA/50
# that validated the grain bill and then ignored it.


# Style scoring lives in ``modules.style_matching``. A second scorer,
# ``calculate_style_match``, used to be here with no caller (#542).


def calculate_hop_current_alpha(
    original_alpha: Number,
    hsi_pct: Number,
    days_stored: Number,
    storage_temp_c: Number = 20.0,
) -> float:
    """Estimate a hop lot's current alpha-acid % after storage (issue #42).

    ``hsi_pct`` is the percent of alpha acids lost over 6 months (182.5 days) at
    20 C (the ``hsi_pct_6m_20c`` field). Decay is modelled exponentially, with the
    rate derived from HSI and roughly doubling per 15 C above 20 C.

    Args:
        original_alpha: fresh alpha-acid percentage (e.g. 12.0).
        hsi_pct: percent alpha lost in 6 months at 20 C (0-100).
        days_stored: days since harvest/packaging.
        storage_temp_c: average storage temperature in C (may be negative).
    """
    aa0 = _coerce_positive(original_alpha, "original_alpha", allow_zero=True)
    hsi = _coerce_positive(hsi_pct, "hsi_pct", allow_zero=True)
    days = _coerce_positive(days_stored, "days_stored", allow_zero=True)
    if aa0 == 0.0 or hsi == 0.0 or days == 0.0:
        return round(aa0, 2)
    hsi = min(hsi, 99.0)  # avoid log(0)
    rate_per_day_20c = -math.log(1.0 - hsi / 100.0) / 182.5
    temp_factor = math.pow(2.0, (float(storage_temp_c) - 20.0) / 15.0)
    remaining = math.exp(-rate_per_day_20c * temp_factor * days)
    return round(aa0 * remaining, 2)


def calculate_compensated_hop_dose(
    recipe_weight: Number,
    recipe_ref_alpha: Number,
    lot_current_alpha: Number,
) -> dict:
    """Adjust a hop addition's weight so an aged lot delivers the recipe bitterness.

    ``required = recipe_weight * (recipe_ref_alpha / lot_current_alpha)``
    """
    weight = _coerce_positive(recipe_weight, "recipe_weight", allow_zero=True)
    ref_alpha = _coerce_positive(recipe_ref_alpha, "recipe_ref_alpha")
    lot_alpha = _coerce_positive(lot_current_alpha, "lot_current_alpha")
    factor = ref_alpha / lot_alpha
    return {
        "compensation_factor": round(factor, 3),
        "compensated_weight": round(weight * factor, 2),
    }
