"""Calculator service layer (#305).

The brewing calculators behind ``/calculators/*``: ABV, IBU, colour, strike
water, priming sugar, yeast starter, dilution, carbonation and its two
inverses, mash pH, the hop schedule, hop substitutions, hop decay and the
juice to back-sweeten a cider with.
Extracted from ``api/endpoints/calculators.py``, which now only declares the
request and response models, calls in here and maps the error below to HTTP
(the "thin routers + service layer" pattern; see
``docs/architecture/service-layer.md``).

The formulas themselves were already in ``modules/brewing_calculations.py``,
``modules/colour.py`` and ``modules/mash_ph.py`` and stay there. What lives
here is what the endpoints did around them: which calculations turn a refused
input into a 422, the colour-unit conversion before Morey, the per-addition
loop of the hop schedule, the hop substitution table and the hop-decay answer.

Everything here is pure: plain values in, plain values (floats and dicts) out,
no database and nothing from FastAPI. A refused input is
:class:`CalculatorInputRefused`; its ``detail`` is the sentence the module
wrote, which is what the endpoint has always answered with.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, Mapping, Optional, Tuple

from modules.brewing_calculations import (
    DEFAULT_CELLS_PER_PACKAGE,
    calculate_abv,
    calculate_ibu_tinseth,
    hop_addition_ibu,
    hop_utilisation,
    calculate_strike_water,
    calculate_priming_sugar,
    calculate_yeast_starter,
    calculate_dilution,
    calculate_carbonation,
    co2_volumes_from_pressure,
    co2_volumes_from_priming,
    calculate_hop_current_alpha,
    calculate_compensated_hop_dose,
)
from modules.colour import calculate_srm_morey, srm_to_ebc, to_lovibond
from modules.mash_ph import estimate_mash_ph
from modules.must import back_sweeten_plan


class CalculatorError(Exception):
    """A request the calculator service refuses; ``detail`` is the message."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class CalculatorInputRefused(CalculatorError):
    """A relation between inputs that the formula refuses (FG above OG, ...).

    Raised only by the calculations that went through ``_answer`` before the
    extraction. The others (priming sugar, carbonation, the two CO2 inverses,
    the hop schedule and hop decay) let a ``ValueError`` through unchanged, as
    they always did.
    """


def _answer(calculation, *args):
    """Run a calculation, turning a refused input into a 422 with its reason.

    The request schemas catch a wrong type, a negative and an unknown key. What
    they cannot express is a relation between two fields -- a final gravity
    above the original one -- and the modules refuse those with ``ValueError``.
    Unhandled, that reached the brewer as a bare 500 "Internal Server Error";
    nobody saw it while these endpoints had no caller. Since #428 the Tools
    tabs call them, so the sentence the module wrote is what comes back.

    (#305: the refusal is now :class:`CalculatorInputRefused`, carrying that
    sentence; the router answers it as the 422.)
    """
    try:
        return calculation(*args)
    except ValueError as exc:
        raise CalculatorInputRefused(str(exc)) from exc


# --------------------------------------------------------------------------- #
# Gravity, bitterness, colour, mash, packaging
# --------------------------------------------------------------------------- #


def abv(original_gravity: float, final_gravity: float) -> float:
    """Calculate Alcohol by Volume (ABV) from original and final gravity readings."""
    return _answer(calculate_abv, original_gravity, final_gravity)


def ibu(
    alpha_acid: float,
    weight_g: float,
    boil_time_min: float,
    batch_size_l: float,
    gravity: float,
) -> float:
    """Calculate International Bitterness Units (IBU) using the Tinseth model."""
    return _answer(
        calculate_ibu_tinseth,
        alpha_acid,
        weight_g,
        boil_time_min,
        batch_size_l,
        gravity,
    )


def srm_and_ebc(
    grain_color: float,
    color_unit: str,
    grain_weight_kg: float,
    batch_size_l: float,
) -> Dict[str, float]:
    """Calculate beer color using the Morey equation.

    Returns both scales: SRM because that is what Morey's equation produces and
    what the colour swatch palette is indexed by, and EBC because that is the
    scale European malt and the style pages are read in. Both come from
    ``modules.colour``, the one place the scales are converted (#427).
    """
    srm = _answer(
        calculate_srm_morey,
        to_lovibond(grain_color, color_unit),
        grain_weight_kg,
        batch_size_l,
    )
    return {"srm": srm, "ebc": srm_to_ebc(srm)}


def strike_water(
    grain_weight_kg: float,
    mash_temp_c: float,
    grain_temp_c: float,
    water_to_grain_ratio: float,
) -> Dict[str, float]:
    """Calculate strike water temperature and volume for mashing."""
    return _answer(
        calculate_strike_water,
        grain_weight_kg,
        mash_temp_c,
        grain_temp_c,
        water_to_grain_ratio,
    )


def priming_sugar(
    volume_l: float,
    carbonation_level: float,
    temp_c: float,
    sugar_type: str,
) -> Dict[str, float]:
    """Calculate priming sugar needed for bottle conditioning."""
    return calculate_priming_sugar(
        volume_l,
        carbonation_level,
        temp_c,
        sugar_type,
    )


def yeast_starter(
    og: float,
    volume_l: float,
    yeast_age_months: float,
    target_cell_count: Optional[float],
    pitch_rate: float,
    cells_per_package: float = DEFAULT_CELLS_PER_PACKAGE,
) -> Dict[str, Any]:
    """Calculate yeast starter requirements."""
    return _answer(
        calculate_yeast_starter,
        og,
        volume_l,
        yeast_age_months,
        target_cell_count,
        pitch_rate,
        cells_per_package,
    )


def dilution(
    current_og: float, current_volume_l: float, target_og: float
) -> Dict[str, float]:
    """Calculate water needed to dilute wort to target gravity."""
    return _answer(
        calculate_dilution,
        current_og,
        current_volume_l,
        target_og,
    )


def back_sweeten(
    volume_l: float,
    gravity: float,
    juice_gravity: Optional[float],
    original_gravity: Optional[float],
    target_gravity: Optional[float],
    target_abv: Optional[float],
) -> Dict[str, Optional[float]]:
    """How much juice brings a finished cider to a gravity or an ABV.

    The formulas are ``modules/must.back_sweeten_plan``; a target no amount
    of juice reaches is refused with its sentence.
    """
    return _answer(
        back_sweeten_plan,
        volume_l,
        gravity,
        juice_gravity,
        original_gravity,
        target_gravity,
        target_abv,
    )


def carbonation(temp_c: float, co2_volumes: float) -> Dict[str, float]:
    """Calculate carbonation pressure for a given temperature and CO2 volume."""
    return calculate_carbonation(
        temp_c,
        co2_volumes,
    )


def co2_from_priming(
    volume_l: float, sugar_g: float, temp_c: float, sugar_type: str
) -> float:
    """What the brewer got, rather than what he should use.

    The inverse of ``/calculators/priming-sugar``: given the sugar actually
    added, the volume it went into and the beer temperature at the time,
    return the carbonation the batch ends up with. This is the number the
    packaging sheet shows live under the priming branch.
    """
    return co2_volumes_from_priming(
        volume_l,
        sugar_g,
        temp_c,
        sugar_type,
    )


def co2_from_pressure(psi: float, temp_c: float) -> float:
    """What the keg holds, rather than what pressure to set.

    The inverse of ``/calculators/carbonation``, and -- with the ``V^2`` term
    restored in release 7 -- a quadratic root rather than a division. This is
    the number the packaging sheet shows live under the forced branch, and it
    is the calculation that identified ``brewfather_data.carbonation.force`` as
    psi.
    """
    return co2_volumes_from_pressure(psi, temp_c)


def water_chemistry(
    water_profile: Mapping[str, Any],
    grist: Iterable[Mapping[str, Any]],
    mash_water_l: Optional[float],
    target_ph: float,
    color_unit: str,
) -> Dict[str, Any]:
    """Estimate mash pH from the mash water and the grain bill.

    Kai Troester's model (2009): the grist's distilled-water pH, shifted by
    Kolbach's residual alkalinity at the mash thickness. Good to about 0.15 pH
    for pale and amber grists; ``notes`` in the answer says which assumptions
    this estimate leaned on. The model and its limits are written up in
    ``modules/mash_ph.py``.

    ``water_profile`` and each line of ``grist`` are the request's models as
    plain dicts (``model_dump()``).
    """
    # The one thing the schema cannot refuse on its own is a grain bill with
    # nothing mashable in it; ``_answer`` returns that sentence as a 422.
    return _answer(
        lambda: estimate_mash_ph(
            water_profile,
            list(grist),
            mash_water_l=mash_water_l,
            target_ph=target_ph,
            colour_unit=color_unit,
        )
    )


# --------------------------------------------------------------------------- #
# Hops
# --------------------------------------------------------------------------- #


def hop_schedule(
    hops: Iterable[Mapping[str, Any]],
    batch_size_l: float,
    boil_gravity: float,
) -> Dict[str, Any]:
    """
    Calculate IBU contributions and utilization for each hop addition in a schedule.

    This endpoint provides detailed analysis of hop additions including:
    - Individual IBU contribution per hop
    - Hop utilization percentage
    - Total IBU for the recipe

    Each hop is a mapping with ``name``, ``alpha_acid``, ``amount_g``,
    ``time_min``, ``type`` and ``form`` (a ``HopAddition`` as a dict). Returns
    ``total_ibu`` and ``hop_contributions``, the fields of
    ``HopScheduleResponse``. A refused input is a ``ValueError``, unmapped, as
    it always was on this route.
    """
    contributions = []
    total_ibu = 0.0

    for hop in hops:
        # Each addition is a boil addition of ``time_min``; its ``form`` gives
        # a pellet the 10 % Brewfather gives it (#454). Both numbers in the row
        # come from the one function the recipe IBU uses, so they cannot come
        # from two different formulas -- this endpoint used to carry its own
        # copy of the utilization term, with 2.71828 in place of e.
        ibu = hop_addition_ibu(
            hop["alpha_acid"],
            hop["amount_g"],
            hop["time_min"],
            batch_size_l,
            boil_gravity,
            form=hop.get("form"),
        )
        utilization = (
            hop_utilisation(boil_gravity, hop["time_min"], form=hop.get("form"))
            * 100
        )

        contributions.append(
            {
                "name": hop["name"],
                "time_min": hop["time_min"],
                "amount_g": hop["amount_g"],
                "ibu": round(ibu, 1),
                "utilization": round(utilization, 1),
                "type": hop.get("type"),
                "form": hop.get("form"),
            }
        )
        total_ibu += ibu

    return {
        "total_ibu": round(total_ibu, 1),
        "hop_contributions": contributions,
    }


# Hop substitution database with characteristics.
#
# Every hop named as a substitute has a row of its own, so it can be returned
# (#542; ``test_every_substitute_has_its_own_row`` holds that). The 16 rows
# from Cascade to East Kent Golding are the original table. The 11 after them
# were added for #542, each from its grower body's or a hop merchant's
# published variety sheet:
#
# - Sterling, Liberty, Crystal, Nugget, Warrior, El Dorado, Azacca and
#   Willamette: USA Hops (Hop Growers of America), "Variety Manual" 2018,
#   alpha range as printed; the characteristics are the sheet's aroma words,
#   shortened.
# - Motueka: Hopsteiner's variety sheet (6.5-8.5 %, "fresh lime, lemon zest").
# - Styrian Golding (Savinjski Golding): Hopsteiner's variety sheet
#   (2.5-6.0 %, "green tea, floral, light pear").
# - Progress: British Hop Association variety page (6-7.5 %, "sweet grass,
#   floral, mint and earthy").
#
# The similarity scores are judgements of character, like the original
# table's; a reverse pair is scored the same both ways where the original
# table already scored one direction.
HOP_SUBSTITUTES: Dict[str, Dict[str, Any]] = {
    "Cascade": {
        "alpha_range": "4.5-7%",
        "characteristics": "Citrus, grapefruit, floral",
        "origin": "USA",
        "substitutes": {
            "Centennial": 85,
            "Amarillo": 78,
            "Citra": 72,
            "Columbus": 65,
        },
    },
    "Centennial": {
        "alpha_range": "9-12%",
        "characteristics": "Citrus, floral, pine",
        "origin": "USA",
        "substitutes": {"Cascade": 85, "Columbus": 80, "Chinook": 75, "Citra": 70},
    },
    "Citra": {
        "alpha_range": "11-13%",
        "characteristics": "Tropical fruit, citrus, passion fruit",
        "origin": "USA",
        "substitutes": {
            "Mosaic": 88,
            "Amarillo": 75,
            "Simcoe": 72,
            "Cascade": 68,
        },
    },
    "Mosaic": {
        "alpha_range": "11.5-13.5%",
        "characteristics": "Tropical fruit, berry, floral",
        "origin": "USA",
        "substitutes": {"Citra": 88, "Simcoe": 80, "Amarillo": 75, "Galaxy": 70},
    },
    "Simcoe": {
        "alpha_range": "12-14%",
        "characteristics": "Pine, citrus, earthy",
        "origin": "USA",
        "substitutes": {
            "Columbus": 82,
            "Amarillo": 78,
            "Mosaic": 75,
            "Chinook": 72,
        },
    },
    "Amarillo": {
        "alpha_range": "8-11%",
        "characteristics": "Orange, grapefruit, floral",
        "origin": "USA",
        "substitutes": {"Cascade": 80, "Citra": 78, "Centennial": 75, "Simcoe": 70},
    },
    "Columbus": {
        "alpha_range": "14-18%",
        "characteristics": "Pungent, earthy, spicy",
        "origin": "USA",
        "substitutes": {
            "Chinook": 85,
            "Magnum": 80,
            "Simcoe": 78,
            "Centennial": 72,
        },
    },
    "Chinook": {
        "alpha_range": "12-14%",
        "characteristics": "Pine, spicy, grapefruit",
        "origin": "USA",
        "substitutes": {
            "Columbus": 85,
            "Nugget": 80,
            "Centennial": 75,
            "Simcoe": 70,
        },
    },
    "Magnum": {
        "alpha_range": "12-17%",
        "characteristics": "Clean bittering, mild aroma",
        "origin": "Germany/USA",
        "substitutes": {
            "Columbus": 82,
            "Warrior": 80,
            "Nugget": 78,
            "Chinook": 75,
        },
    },
    "Saaz": {
        "alpha_range": "3-4.5%",
        "characteristics": "Earthy, herbal, spicy",
        "origin": "Czech Republic",
        "substitutes": {
            "Sterling": 85,
            "Liberty": 82,
            "Tettnanger": 78,
            "Hallertau": 75,
        },
    },
    "Hallertau": {
        "alpha_range": "3.5-5.5%",
        "characteristics": "Mild, pleasant, slightly spicy",
        "origin": "Germany",
        "substitutes": {
            "Tettnanger": 88,
            "Liberty": 85,
            "Crystal": 80,
            "Saaz": 75,
        },
    },
    "Tettnanger": {
        "alpha_range": "3.5-5.5%",
        "characteristics": "Floral, herbal, spicy",
        "origin": "Germany",
        "substitutes": {
            "Hallertau": 88,
            "Saaz": 82,
            "Liberty": 80,
            "Sterling": 78,
        },
    },
    "Galaxy": {
        "alpha_range": "13-15%",
        "characteristics": "Passion fruit, peach, citrus",
        "origin": "Australia",
        "substitutes": {"Citra": 75, "Mosaic": 72, "El Dorado": 70, "Azacca": 68},
    },
    "Nelson Sauvin": {
        "alpha_range": "12-14%",
        "characteristics": "White wine, gooseberry, grape",
        "origin": "New Zealand",
        "substitutes": {
            "Motueka": 78,
            "Galaxy": 72,
            "Citra": 68,
            "Amarillo": 65,
        },
    },
    "Fuggle": {
        "alpha_range": "4-5.5%",
        "characteristics": "Earthy, woody, mild",
        "origin": "UK",
        "substitutes": {
            "Willamette": 88,
            "Styrian Golding": 85,
            "East Kent Golding": 82,
        },
    },
    "East Kent Golding": {
        "alpha_range": "4.5-6.5%",
        "characteristics": "Earthy, floral, honey",
        "origin": "UK",
        "substitutes": {
            "Fuggle": 85,
            "Willamette": 82,
            "Styrian Golding": 80,
            "Progress": 75,
        },
    },
    "Sterling": {
        "alpha_range": "6-9%",
        "characteristics": "Herbal, spicy, hint of floral and citrus",
        "origin": "USA",
        "substitutes": {
            "Saaz": 85,
            "Tettnanger": 78,
            "Liberty": 75,
            "Hallertau": 72,
        },
    },
    "Liberty": {
        "alpha_range": "3-5%",
        "characteristics": "Mild, slightly spicy",
        "origin": "USA",
        "substitutes": {
            "Hallertau": 85,
            "Saaz": 82,
            "Tettnanger": 80,
            "Crystal": 78,
        },
    },
    "Crystal": {
        "alpha_range": "3.5-5.5%",
        "characteristics": "Mild, spicy, floral",
        "origin": "USA",
        "substitutes": {"Hallertau": 80, "Liberty": 78, "Tettnanger": 75},
    },
    "Nugget": {
        "alpha_range": "11.5-14%",
        "characteristics": "Lime, ginger, pineapple, geranium",
        "origin": "USA",
        "substitutes": {
            "Chinook": 80,
            "Magnum": 78,
            "Columbus": 75,
            "Warrior": 72,
        },
    },
    "Warrior": {
        "alpha_range": "15-18%",
        "characteristics": "Clean bittering, very mild aroma",
        "origin": "USA",
        "substitutes": {"Magnum": 80, "Columbus": 78, "Nugget": 72},
    },
    "El Dorado": {
        "alpha_range": "14-16%",
        "characteristics": "Tropical fruit, pear, watermelon, stone fruit",
        "origin": "USA",
        "substitutes": {
            "Citra": 72,
            "Galaxy": 70,
            "Azacca": 70,
            "Mosaic": 68,
        },
    },
    "Azacca": {
        "alpha_range": "14-16%",
        "characteristics": "Mango, papaya, orange, grapefruit, pine",
        "origin": "USA",
        "substitutes": {
            "Citra": 72,
            "El Dorado": 70,
            "Mosaic": 70,
            "Galaxy": 68,
        },
    },
    "Motueka": {
        "alpha_range": "6.5-8.5%",
        "characteristics": "Fresh lime, lemon zest, citrus",
        "origin": "New Zealand",
        "substitutes": {"Nelson Sauvin": 78, "Saaz": 70, "Sterling": 65},
    },
    "Willamette": {
        "alpha_range": "4-6%",
        "characteristics": "Mild, slightly spicy, pleasant",
        "origin": "USA",
        "substitutes": {
            "Fuggle": 88,
            "East Kent Golding": 82,
            "Styrian Golding": 80,
            "Progress": 72,
        },
    },
    "Styrian Golding": {
        "alpha_range": "2.5-6%",
        "characteristics": "Green tea, floral, light pear",
        "origin": "Slovenia",
        "substitutes": {
            "Fuggle": 85,
            "East Kent Golding": 80,
            "Willamette": 80,
            "Progress": 70,
        },
    },
    "Progress": {
        "alpha_range": "6-7.5%",
        "characteristics": "Sweet grass, floral, mint, earthy",
        "origin": "UK",
        "substitutes": {
            "East Kent Golding": 75,
            "Fuggle": 75,
            "Willamette": 72,
            "Styrian Golding": 70,
        },
    },
}


def alpha_bounds(alpha_range: str) -> Tuple[float, float]:
    """``"4.5-7%"`` -> ``(4.5, 7.0)``: a row's alpha range as numbers."""
    low, high = alpha_range.rstrip("%").split("-")
    return float(low), float(high)


def _alpha_distance(alpha_acid: float, alpha_range: str) -> float:
    """How far ``alpha_acid`` lies outside the range; 0 inside it."""
    low, high = alpha_bounds(alpha_range)
    return max(low - alpha_acid, 0.0, alpha_acid - high)


def hop_substitutions(
    hop_name: str, alpha_acid: Optional[float] = None
) -> Dict[str, Any]:
    """
    Suggest hop substitutions based on hop characteristics.

    Returns a list of alternative hops that can substitute for the requested variety,
    with similarity scores and detailed characteristics.

    The answer is ``original_hop`` (the table's spelling when the hop is
    known, the name as sent but trimmed when it is not) and ``substitutes``,
    the fields of ``HopSubstitutionResponse``.

    Order: without ``alpha_acid``, highest similarity first. With it (the
    alpha of the lot the brewer has, which the hop schedule sends), the
    substitute whose typical alpha range is closest to it comes first -- 0
    when it falls inside the range -- so the swap keeps the bitterness with
    the least change of weight; equal distances go by similarity (#542).
    """
    hop_name_normalized = hop_name.strip()

    # Try to find exact match (case-insensitive)
    hop_info = None
    for key, value in HOP_SUBSTITUTES.items():
        if key.lower() == hop_name_normalized.lower():
            hop_info = value
            hop_name_normalized = key
            break

    if not hop_info:
        # Return empty substitutes if hop not found
        return {"original_hop": hop_name_normalized, "substitutes": []}

    # Build substitution list. Every substitute has a row (see the table).
    substitutes = []
    for sub_name, similarity in hop_info["substitutes"].items():
        sub_info = HOP_SUBSTITUTES[sub_name]
        substitutes.append(
            {
                "name": sub_name,
                "alpha_acid_range": sub_info["alpha_range"],
                "similarity_score": float(similarity),
                "characteristics": sub_info["characteristics"],
                "origin": sub_info["origin"],
            }
        )

    if alpha_acid is None:
        # Sort by similarity score (descending)
        substitutes.sort(key=lambda x: x["similarity_score"], reverse=True)
    else:
        substitutes.sort(
            key=lambda x: (
                _alpha_distance(alpha_acid, x["alpha_acid_range"]),
                -x["similarity_score"],
            )
        )

    return {"original_hop": hop_name_normalized, "substitutes": substitutes}


def hop_decay(
    original_alpha: float,
    hsi_pct: float,
    days_stored: float,
    storage_temp_c: float,
    recipe_weight: Optional[float] = None,
    recipe_ref_alpha: Optional[float] = None,
) -> Dict[str, Optional[float]]:
    """Estimate a hop lot's current alpha and, if a recipe addition is given, the
    weight needed for the same bitterness from the aged lot (issue #42).

    Returns ``current_alpha``, ``decay_factor``, ``compensated_weight`` and
    ``compensation_factor``, the fields of ``HopDecayResponse``.
    """
    current = calculate_hop_current_alpha(
        original_alpha,
        hsi_pct,
        days_stored,
        storage_temp_c,
    )
    decay_factor = (
        round(current / original_alpha, 3)
        if original_alpha
        else 0.0
    )
    compensated_weight = None
    compensation_factor = None
    if (
        recipe_weight is not None
        and recipe_ref_alpha is not None
        and current > 0
    ):
        comp = calculate_compensated_hop_dose(
            recipe_weight, recipe_ref_alpha, current
        )
        compensated_weight = comp["compensated_weight"]
        compensation_factor = comp["compensation_factor"]
    return {
        "current_alpha": current,
        "decay_factor": decay_factor,
        "compensated_weight": compensated_weight,
        "compensation_factor": compensation_factor,
    }
