"""Reusable, alias-aware product-matching logic.

This is the pure "service layer" for matching supplier products to ingredient
library items. It is independent of FastAPI / SQLAlchemy so it can be unit
tested directly and reused by both the per-product and bulk match endpoints.

Improvements over the original name-only matching (issue #39):
  * Considers a library item's ``aliases`` (translations / distributor names /
    abbreviations), not just its primary name, so matches still work when the
    supplier's name differs from the canonical one.
  * Normalizes manufacturer noise, accents and packaging tokens before scoring.
  * Optionally boosts the score when the manufacturer matches.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable, Optional, Sequence, Tuple

from logger_config import get_logger

logger = get_logger(__name__)

try:
    from fuzzywuzzy import fuzz
    FUZZY_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised only when dep is missing
    # fuzzywuzzy is optional and not in requirements.txt, so this is the usual
    # case: the built-in token matcher below is what normally runs.
    FUZZY_AVAILABLE = False
    logger.debug("fuzzywuzzy not installed - using the built-in token matcher")

# Standalone packaging / unit noise that should not influence a name match.
_NOISE_TOKENS = {
    "kg", "g", "gr", "gram", "grams", "mg", "l", "ml", "cl", "dl",
    "pcs", "pc", "pack", "tablet", "tablets", "tab", "tabs", "bag",
    "sack", "x", "ea",
}

# Glued/spaced packaging quantities like "1kg", "250 g", "500ml", "5 tablets".
_PACK_RE = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*"
    r"(?:kg|g|gr|mg|l|ml|cl|dl|pcs|pc|tab|tabs|tablet|tablets)\b"
)
_NOISE_RE = re.compile(r"[^a-z0-9]+")


def normalize_name(value: Optional[str]) -> str:
    """Lower-case, strip accents and packaging/unit noise.

    e.g. ``"Slot Karamel 150 EBC 1kg"`` -> ``"slot karamel 150 ebc"``.
    """
    if not value:
        return ""
    # Strip accents (Karamél -> Karamel) so cross-language names align.
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_value = "".join(c for c in decomposed if not unicodedata.combining(c))
    lowered = _PACK_RE.sub(" ", ascii_value.lower())
    tokens = [t for t in _NOISE_RE.split(lowered) if t]
    kept = [t for t in tokens if t not in _NOISE_TOKENS]
    return " ".join(kept)


def _ratio(a: str, b: str) -> float:
    """Similarity of two already-normalized strings (0..100).

    Uses fuzzywuzzy's token-sort ratio when available, otherwise a token-set
    Dice coefficient so matching stays useful without the optional dependency.
    """
    if not a or not b:
        return 0.0
    if a == b:
        return 100.0
    if FUZZY_AVAILABLE:
        return float(fuzz.token_sort_ratio(a, b))
    ta, tb = set(a.split()), set(b.split())
    if not ta or not tb:
        return 0.0
    return 100.0 * 2 * len(ta & tb) / (len(ta) + len(tb))


def score_names(
    product_name: str,
    candidate_name: str,
    aliases: Optional[Iterable[str]] = None,
) -> float:
    """Best normalized similarity of ``product_name`` against the candidate's
    primary name and any of its aliases (0..100)."""
    p = normalize_name(product_name)
    names = [candidate_name, *(aliases or [])]
    return max((_ratio(p, normalize_name(n)) for n in names if n), default=0.0)


def manufacturer_matches(
    product_manufacturer: Optional[str],
    candidate_manufacturer: Optional[str],
) -> bool:
    pm = normalize_name(product_manufacturer)
    cm = normalize_name(candidate_manufacturer)
    if not pm or not cm:
        return False
    return _ratio(pm, cm) >= 85.0


def score_candidate(
    product_name: str,
    candidate_name: str,
    aliases: Optional[Iterable[str]] = None,
    product_manufacturer: Optional[str] = None,
    candidate_manufacturer: Optional[str] = None,
    manufacturer_boost: float = 5.0,
) -> float:
    """Overall match score (0..100), alias-aware with an optional small boost
    when the manufacturer also matches."""
    score = score_names(product_name, candidate_name, aliases)
    if score > 0 and manufacturer_matches(
        product_manufacturer, candidate_manufacturer
    ):
        score = min(100.0, score + manufacturer_boost)
    return score


def best_match(
    product_name: str,
    candidates: Sequence,
    product_manufacturer: Optional[str] = None,
) -> Tuple[Optional[object], float]:
    """Return ``(best_candidate, score)`` over an iterable of objects exposing
    ``.name`` and optionally ``.aliases`` / ``.manufacturer``."""
    best_obj = None
    best_score = 0.0
    for c in candidates:
        score = score_candidate(
            product_name,
            getattr(c, "name", "") or "",
            getattr(c, "aliases", None),
            product_manufacturer,
            getattr(c, "manufacturer", None),
        )
        if score > best_score:
            best_score = score
            best_obj = c
    return best_obj, best_score
