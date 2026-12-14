"""Beer-style matching/scoring service (issue #4).

Pure scoring logic for matching recipe vitals (OG/FG/ABV/IBU/SRM) against beer
style ranges, factored out of ``api/endpoints/beer_styles.py`` so the router
stays thin and this logic is unit-testable. See
``docs/architecture/service-layer.md``.

Functions are pure: they read plain numbers and (duck-typed) style objects that
expose the ``*_min`` / ``*_max`` range attributes — no DB, no I/O.
"""

from __future__ import annotations

from typing import Any, List, Optional, Tuple

from modules.colour import ebc_to_srm


def distance_to_range(
    value: Optional[float], low: Optional[float], high: Optional[float]
) -> Optional[float]:
    """0 if ``value`` is within ``[low, high]``, else the distance to the nearest
    bound. ``None`` if any input is missing/non-numeric."""
    if value is None or low is None or high is None:
        return None
    try:
        low_f = float(low)
        high_f = float(high)
        val_f = float(value)
    except (TypeError, ValueError):
        return None
    if low_f <= val_f <= high_f:
        return 0.0
    if val_f < low_f:
        return float(low_f - val_f)
    return float(val_f - high_f)


def srm_bound(srm, ebc) -> Optional[float]:
    """A style's colour bound in SRM: its SRM column, else its EBC one converted.

    ``is not None`` rather than truthiness: an SRM bound of 0 is a bound, not
    a reason to fall back to EBC (#536).
    """
    if srm is not None:
        return srm
    return ebc_to_srm(ebc) if ebc is not None else None


def score_style(
    style: Any, og=None, fg=None, abv=None, ibu=None, srm=None
) -> Tuple[float, List[str]]:
    """Sum of per-parameter distances (lower = closer); ``inf`` if nothing could
    be compared. Also returns the list of parameters that were compared."""
    distances = []
    matched = []

    d = distance_to_range(abv, style.abv_min, style.abv_max)
    if d is not None:
        distances.append(d)
        matched.append("abv")

    d = distance_to_range(ibu, style.ibu_min, style.ibu_max)
    if d is not None:
        distances.append(d)
        matched.append("ibu")

    d = distance_to_range(og, style.og_min, style.og_max)
    if d is not None:
        distances.append(d)
        matched.append("og")

    d = distance_to_range(fg, style.fg_min, style.fg_max)
    if d is not None:
        distances.append(d)
        matched.append("fg")

    color_low = srm_bound(style.color_min_srm, style.color_min_ebc)
    color_high = srm_bound(style.color_max_srm, style.color_max_ebc)
    d = distance_to_range(srm, color_low, color_high)
    if d is not None:
        distances.append(d)
        matched.append("color")

    if not distances:
        return float("inf"), matched
    return float(sum(distances)), matched


def calculate_match_percentage(value, min_val, max_val, tolerance_factor=0.25):
    """Per-parameter match: ``(percentage, in_range, deviation)`` or
    ``(None, None, None)`` when inputs are missing/non-numeric."""
    if value is None or min_val is None or max_val is None:
        return None, None, None

    try:
        v = float(value)
        lo = float(min_val)
        hi = float(max_val)
    except (TypeError, ValueError):
        return None, None, None

    # In range = 100%
    if lo <= v <= hi:
        return 100.0, True, 0.0

    # Calculate deviation
    range_size = hi - lo
    if range_size <= 0:
        range_size = max(hi, 1.0) * 0.1

    tolerance = range_size * tolerance_factor
    deviation = (lo - v) if v < lo else (v - hi)

    # Linear decay from 100% at boundary to 0% at tolerance distance
    max_dev = max(tolerance, range_size * 0.5)
    score = max(0, 100 * (1 - abs(deviation) / max_dev))

    return round(score, 1), False, round(deviation, 3)


def calculate_centrality_score(value, min_val, max_val, edge_score=0.82):
    """Per-parameter match by *centrality*: ``(score, in_range, deviation)`` or
    ``(None, None, None)`` when inputs are missing/non-numeric.

    Unlike :func:`calculate_match_percentage`, which returns a flat ``100`` for
    *anything* inside ``[min, max]`` (so a beer sitting inside the broad,
    overlapping ranges of many unrelated styles reads as a perfect match to all
    of them), this rewards values near the *center* of the range and decays
    smoothly toward — and past — the edges.

    The curve is a Gaussian anchored so the score is ``100`` at the midpoint and
    ``edge_score * 100`` at each boundary (``|z| = 1``), continuing to fall off
    outside the range. Because each style's own half-width normalises the
    distance, being dead-centre in a *narrow* style beats barely fitting a broad
    one, and two different styles no longer tie at 100% unless the beer is truly
    central to both. ``in_range`` still reflects strict ``[min, max]`` membership
    for the per-parameter breakdown.
    """
    if value is None or min_val is None or max_val is None:
        return None, None, None
    try:
        v = float(value)
        lo = float(min_val)
        hi = float(max_val)
    except (TypeError, ValueError):
        return None, None, None

    if lo > hi:  # defensive: tolerate inverted bounds in source data
        lo, hi = hi, lo

    in_range = lo <= v <= hi
    mid = (lo + hi) / 2.0
    half = (hi - lo) / 2.0

    if half <= 0:
        # Degenerate point range: exact hit is perfect, else mild absolute decay.
        if v == mid:
            return 100.0, True, 0.0
        denom = abs(mid) * 0.1 or 1.0
        z = (v - mid) / denom
    else:
        z = (v - mid) / half

    # 100 at centre; == edge_score*100 at the boundary; smooth Gaussian beyond.
    score = round(100.0 * (edge_score ** (z * z)), 1)
    deviation = 0.0 if in_range else round((lo - v) if v < lo else (v - hi), 3)
    return score, in_range, deviation


# Typical span of each parameter's style range — used to penalize very broad
# (unspecific) ranges that trivially contain any value (issue #47).
STYLE_PARAM_TYPICAL_WIDTH = {
    "og": 0.020,
    "fg": 0.012,
    "abv": 4.0,
    "ibu": 40.0,
    "color": 20.0,
}


def param_specificity(min_val, max_val, typical_width):
    """0-100 narrowness score for a style range (100 = pinpoint, →0 as it widens
    past the typical span). Returns None when the range is absent."""
    if min_val is None or max_val is None:
        return None
    try:
        width = abs(float(max_val) - float(min_val))
    except (TypeError, ValueError):
        return None
    return round(max(0.0, 100.0 * (1.0 - min(1.0, width / typical_width))), 1)


def rating_for_confidence(confidence, coverage_score, compared_count):
    """Map a confidence score to its rating tier, applying the sparse-coverage /
    too-few-params guards. Exposed separately so callers that adjust confidence
    after the fact (e.g. the character cross-check) can re-derive the tier."""
    if compared_count < 3:
        return "low_confidence"
    if confidence >= 85:
        rating = "excellent"
    elif confidence >= 70:
        rating = "good"
    elif confidence >= 50:
        rating = "fair"
    elif confidence >= 30:
        rating = "weak"
    else:
        rating = "low_confidence"
    # Hard cap: weak coverage can't be "good"/"excellent".
    if coverage_score < 60 and rating in ("excellent", "good"):
        rating = "fair"
    return rating


def confidence_and_rating(overall_match, coverage_score, specificity_score,
                          compared_count):
    """Combine match/coverage/specificity into a confidence score + rating tier.

    Guards against false-perfect matches: a style scored on too few parameters,
    or with poor coverage, can't earn a top rating no matter how high the raw
    match is.
    """
    confidence = round(
        overall_match * 0.7 + coverage_score * 0.2 + specificity_score * 0.1, 1
    )
    return confidence, rating_for_confidence(
        confidence, coverage_score, compared_count
    )


# Distinctive character signals that vitals (OG/FG/ABV/IBU/colour) cannot capture
# but that strongly separate otherwise numerically-identical styles — e.g. a sour
# Flanders Red vs a clean American Amber, which share the same vital ranges.
# Detected in the recipe's ingredients (frontend) and in a style's BJCP/BA prose
# (here) by case-insensitive keyword scan.
# High-precision, ingredient/name-oriented keywords. Deliberately NOT scanned
# over flavour/aroma prose, which is full of negations ("roasted malt absent")
# and fruit descriptors ("tart cherry"); a style's `name` + `ingredients` list
# what's actually in the beer. Bare "lacto"/"acid" are excluded on purpose —
# they false-match "lactose" (milk stout) and "acidulated malt" (clean lagers).
CHARACTER_SIGNAL_KEYWORDS = {
    "sour": ["sour", "brett", "lambic", "gueuze", "geuze", "gose",
             "lactobacillus", "pediococcus", "acetic", "wild ferment"],
    "roast": ["roast", "black patent", "black malt", "carafa", "chocolate malt"],
    "smoke": ["smoke", "rauch", "peat", "beechwood"],
}
DISTINCTIVE_SIGNALS = tuple(CHARACTER_SIGNAL_KEYWORDS.keys())

# Bounded confidence adjustment: a contradiction demotes hard (the beer is
# probably a different style), agreement nudges the right style up a little.
_SIGNAL_AGREE_BONUS = 5.0
_SIGNAL_RECIPE_ONLY_PENALTY = 25.0   # beer has the trait, style doesn't
_SIGNAL_STYLE_ONLY_PENALTY = 15.0    # style needs the trait, beer lacks it


def detect_style_character(text):
    """The set of distinctive character signals a style's descriptive prose
    expresses (sour/roast/smoke). ``text`` should be the style's name + aroma +
    flavour + ingredients + overall impression, concatenated."""
    if not text:
        return set()
    low = str(text).lower()
    return {
        sig
        for sig, kws in CHARACTER_SIGNAL_KEYWORDS.items()
        if any(kw in low for kw in kws)
    }


def character_adjustment(recipe_signals, style_signals):
    """Confidence delta + human-readable reasons from comparing a recipe's
    detected character to a style's. Distinctive traits vitals miss: a mismatch
    is strong evidence the beer is a different style. Returns ``(delta, reasons)``.
    """
    recipe_signals = set(recipe_signals or ())
    style_signals = set(style_signals or ())
    delta = 0.0
    reasons = []
    for sig in DISTINCTIVE_SIGNALS:
        in_recipe = sig in recipe_signals
        in_style = sig in style_signals
        if in_recipe and in_style:
            delta += _SIGNAL_AGREE_BONUS
            reasons.append(f"{sig} character matches this style")
        elif in_recipe and not in_style:
            delta -= _SIGNAL_RECIPE_ONLY_PENALTY
            reasons.append(f"{sig} character is not typical of this style")
        elif in_style and not in_recipe:
            delta -= _SIGNAL_STYLE_ONLY_PENALTY
            reasons.append(f"this style expects a {sig} character your recipe lacks")
    return round(delta, 1), reasons


# ── Ale vs lager ────────────────────────────────────────────────────────────
# The deepest split in beer: different yeast and fermentation temperature, which
# the numeric vitals (OG/FG/ABV/IBU/colour) cannot see at all. An India Pale
# Lager and an IPA can share identical vitals yet are fundamentally different
# beers, so a cross-family match must be demoted hard — like a character
# contradiction. Classification is best-effort from the style NAME only; when a
# style can't be confidently classified we return None and make no judgement
# (no penalty), so an unusual/hybrid name can never be wrongly punished.

# Lager keywords are checked BEFORE ale keywords so e.g. "Baltic Porter" (a
# lager) isn't caught by the "porter" ale keyword.
_LAGER_NAME_KEYWORDS = (
    "baltic porter", "california common", "steam beer",
    "lager", "pilsner", "pilsener", "pils", "bock", "helles", "märzen",
    "marzen", "oktoberfest", "festbier", "schwarzbier", "dunkel", "vienna",
    "kellerbier", "zwickel", "dortmunder", "eisbock",
)
_ALE_NAME_KEYWORDS = (
    "ale", "ipa", "stout", "porter", "saison", "bitter", "mild",
    "barleywine", "barley wine", "tripel", "dubbel", "quadrupel", "quad",
    "kölsch", "kolsch", "altbier", "gose", "lambic", "gueuze", "geuze",
    "berliner", "flanders",
)
# Wheat ales (top-fermented) whose names contain lager keywords — e.g.
# "Dunkelweizen" ("dunkel") or "Weizenbock" ("bock"). Checked first so they
# resolve to ale, not lager.
_WHEAT_ALE_KEYWORDS = ("weizen", "weiss", "weisse", "witbier", "hefeweizen")

# A confirmed ale-vs-lager contradiction is very strong evidence of a different
# beer — demote roughly on par with a distinctive-character contradiction.
_FAMILY_CONTRADICTION_PENALTY = 35.0


def classify_fermentation_family(name):
    """Best-effort ale/lager classification of a beer style from its name.

    Returns ``"ale"``, ``"lager"`` or ``None`` (unknown / hybrid we won't judge).
    """
    if not name:
        return None
    low = str(name).lower()
    if any(kw in low for kw in _WHEAT_ALE_KEYWORDS):
        return "ale"
    if any(kw in low for kw in _LAGER_NAME_KEYWORDS):
        return "lager"
    if any(kw in low for kw in _ALE_NAME_KEYWORDS):
        return "ale"
    return None


def family_adjustment(recipe_family, style_family):
    """Confidence delta + reason for an ale-vs-lager contradiction.

    Only fires when both families are known and differ. Returns
    ``(delta, reasons)`` — a large negative delta demotes the mismatched style.
    """
    if recipe_family and style_family and recipe_family != style_family:
        art = {"ale": "an", "lager": "a"}
        return -_FAMILY_CONTRADICTION_PENALTY, [
            f"This is {art[style_family]} {style_family}; your recipe is "
            f"{art[recipe_family]} {recipe_family} — a different fermentation family"
        ]
    return 0.0, []
