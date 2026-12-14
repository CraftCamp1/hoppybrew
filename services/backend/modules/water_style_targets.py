"""Curated recommended water ion ranges per beer-style family (issue #135).

Beer styles currently carry no water/ion data, so this module provides a
static, well-established mapping of recommended ion ranges (ppm) and SO4:Cl
balance per style *family*. It is intentionally coarse (by family / by
desired malt<->hop balance) and can be refined per BJCP style over time.

Kept as a plain Python constant (no DB column) so it needs no schema change.
"""

from __future__ import annotations

from typing import Optional

# The six ions a water profile tracks, in a stable display order.
ION_KEYS = (
    "calcium",
    "magnesium",
    "sodium",
    "chloride",
    "sulfate",
    "bicarbonate",
)


def _ranges(ca, mg, na, cl, so4, hco3) -> dict:
    """Build the ``{ion: {min, max}}`` map from (min, max) tuples."""
    pairs = (ca, mg, na, cl, so4, hco3)
    return {
        key: {"min": float(lo), "max": float(hi)}
        for key, (lo, hi) in zip(ION_KEYS, pairs)
    }


# Recommended ion ranges (ppm) + SO4:Cl balance per style family. Values are
# typical target brewing-water ranges drawn from common brewing references.
WATER_STYLE_TARGETS: dict[str, dict] = {
    "soft_pale_lager": {
        "label": "Pale Lager / Pilsner",
        "description": "Very soft water (classic Pilsen); let malt and noble hops speak.",
        "ions": _ranges((5, 40), (0, 10), (0, 15), (5, 40), (5, 50), (0, 40)),
        "so4_cl": {"min": 0.7, "max": 1.5, "balance": "balanced"},
    },
    "hoppy_pale_ale": {
        "label": "Hoppy Pale Ale / IPA",
        "description": "Sulfate-forward (Burton-style) to accentuate hop bitterness and snap.",
        "ions": _ranges((50, 150), (0, 30), (0, 50), (0, 100), (150, 350), (0, 50)),
        "so4_cl": {"min": 1.5, "max": 9.0, "balance": "hoppy"},
    },
    "juicy_neipa": {
        "label": "NEIPA / Juicy IPA",
        "description": "Chloride-forward for a soft, full, juicy mouthfeel.",
        "ions": _ranges((50, 150), (0, 20), (0, 50), (100, 200), (50, 100), (0, 50)),
        "so4_cl": {"min": 0.3, "max": 0.7, "balance": "malty"},
    },
    "balanced_amber": {
        "label": "Amber / Balanced Ale",
        "description": "Balanced sulfate and chloride for malt/hop equilibrium.",
        "ions": _ranges((50, 150), (0, 30), (0, 60), (50, 100), (50, 150), (0, 100)),
        "so4_cl": {"min": 0.8, "max": 1.3, "balance": "balanced"},
    },
    "malty_dark": {
        "label": "Stout / Porter / Dark",
        "description": "Higher bicarbonate (Dublin-style) to buffer dark, acidic malts.",
        "ions": _ranges((50, 150), (0, 30), (0, 60), (30, 90), (30, 90), (100, 250)),
        "so4_cl": {"min": 0.5, "max": 1.0, "balance": "malty"},
    },
    "wheat": {
        "label": "Wheat / Hefeweizen / Wit",
        "description": "Soft, low-sulfate water to keep a rounded, bready character.",
        "ions": _ranges((30, 100), (0, 30), (0, 40), (30, 90), (30, 90), (0, 100)),
        "so4_cl": {"min": 0.5, "max": 1.0, "balance": "malty"},
    },
}

DEFAULT_FAMILY = "balanced_amber"

# Keyword -> family resolution, checked as case-insensitive substrings of a
# style name/category. Order matters: more specific terms come first.
_KEYWORD_FAMILY: tuple[tuple[str, str], ...] = (
    ("neipa", "juicy_neipa"),
    ("new england", "juicy_neipa"),
    ("hazy", "juicy_neipa"),
    ("juicy", "juicy_neipa"),
    ("double ipa", "hoppy_pale_ale"),
    ("imperial ipa", "hoppy_pale_ale"),
    ("ipa", "hoppy_pale_ale"),
    ("pale ale", "hoppy_pale_ale"),
    ("bitter", "hoppy_pale_ale"),
    ("pilsner", "soft_pale_lager"),
    ("pilsener", "soft_pale_lager"),
    ("pils", "soft_pale_lager"),
    ("lager", "soft_pale_lager"),
    ("helles", "soft_pale_lager"),
    ("kolsch", "soft_pale_lager"),
    ("kölsch", "soft_pale_lager"),
    ("stout", "malty_dark"),
    ("porter", "malty_dark"),
    ("schwarz", "malty_dark"),
    ("dark", "malty_dark"),
    ("brown", "malty_dark"),
    ("hefe", "wheat"),
    ("weizen", "wheat"),
    ("weiss", "wheat"),
    ("wit", "wheat"),
    ("wheat", "wheat"),
    ("amber", "balanced_amber"),
    ("esb", "balanced_amber"),
    ("red ale", "balanced_amber"),
)


def resolve_style_family(style: Optional[str]) -> Optional[str]:
    """Map a free-text style name/category to a target family key, or None."""
    if not style:
        return None
    s = style.strip().lower()
    if not s:
        return None
    # Exact family key match first (e.g. callers passing the key directly).
    if s in WATER_STYLE_TARGETS:
        return s
    for keyword, family in _KEYWORD_FAMILY:
        if keyword in s:
            return family
    return None


def get_style_target(style: Optional[str]) -> Optional[dict]:
    """Return the recommended target dict for a style, resolving its family.

    The returned dict includes the resolved ``family`` key alongside the
    family's ``label``/``description``/``ions``/``so4_cl`` so the caller knows
    which family matched.
    """
    family = resolve_style_family(style)
    if family is None:
        return None
    target = WATER_STYLE_TARGETS[family]
    return {"family": family, "query": style, **target}
