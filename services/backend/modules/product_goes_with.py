"""What goes with a product (#712): the pure part.

A curated map between our subcategories (``modules/product_taxonomy.py``):
what a brewer buying one kind of thing usually needs with it, each with the
one-line reason the product page prints. A keg wants a coupler, a CO2
regulator, gas and beer line, keg seals and a sanitiser; a fermenter an
airlock, a hydrometer, a thermometer and a sanitiser; hops and malts want
yeast. Some links need a matching size or system: a 1.5" tri-clamp
ferrule wants a clamp and a gasket of the same 1.5", and a ball-lock keg
ball-lock disconnects.

The service (``product_goes_with_service.py``) picks the products; this
module only says which kinds go together and how well a candidate fits.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, FrozenSet, Iterable, Optional, Tuple

from modules.product_taxonomy import SUBCATEGORY_PARENT, TAG_LABELS, classify_name, has_stem, normalise


@dataclass(frozen=True)
class Complement:
    """One kind of thing that goes with another."""
    subcategory: str
    reason: str
    # The candidate must share one of the product's tags of these kinds
    # (when the product has any): sizes, keg systems, thread sizes.
    same: Tuple[str, ...] = ()
    # The candidate's name must have one of these stems (a broad kind such
    # as "brewing accessories" narrowed to hop bags and spiders).
    words: Tuple[str, ...] = ()


# Tag groups a link can ask to match.
SIZE_GROUPS: Dict[str, FrozenSet[str]] = {
    "tc": frozenset({"tc-0.75", "tc-1.5", "tc-2", "tc-3", "tc-4"}),
    "keg-system": frozenset({"ball-lock", "pin-lock", "keg-a", "keg-s", "keg-m", "keg-d", "mini-keg"}),
    "line": frozenset(t for t in TAG_LABELS if t.startswith("line-")),
    "thread": frozenset({"mfl", "unf-1-1/8", "w21.8", "g3/4", "w24.32", "tr21", "m11x1"}),
    "cap": frozenset({"cap-26mm", "cap-29mm"}),
}

# Product lines: a FermZilla lid fits a FermZilla.
FAMILY_TAGS = frozenset({
    "fermzilla", "brewzilla", "conicus", "brewster", "ferminator", "nukatap", "intertap",
    "lindr", "blowtie", "rapt", "cannular", "itap", "pygmy", "oxebar", "sodastream",
})
# Tags that say what a product fits, worth naming in a reason ("fits Ball
# lock"): the sizes and systems, and the product lines.
FIT_TAGS = frozenset().union(*SIZE_GROUPS.values()) | FAMILY_TAGS | {"duotight", "camlock", "tri-clamp"}

_SANITISE = Complement("cleaners-sanitisers", "Sanitise it before use")
# A regulator itself, not a CO2 bulb or an adapter.
_REGULATOR = ("redukcn ventil", "regulator", "reduktor", "*nyomascsokkento", "regulat")
_KEG_WORDS = ("kyvet", "keg", "corny", "cornelius", "o kruz", "o ring", "hordo", "sud")

COMPLEMENTS: Dict[str, Tuple[Complement, ...]] = {
    # Ingredients
    "malts": (
        Complement("yeast", "Yeast for the brew"),
        Complement("hops", "Hops for the brew"),
        Complement("milling", "Crush the malt"),
        Complement("water-treatment", "Adjust the mash water"),
    ),
    "hops": (
        Complement("yeast", "Yeast for the brew"),
        Complement("malts", "Malt for the brew"),
        Complement("brewing-accessories", "Hop spider or bag for the boil",
                   words=("hop", "chmel", "komlo", "sacok", "vreck", "spider", "sock", "bag")),
    ),
    "yeast": (
        Complement("additives", "Yeast nutrient and finings"),
        Complement("fermenter-accessories", "Airlock and bung for the fermenter",
                   words=("kvasn zatk", "fermentacn zatk", "airlock", "zatk", "bung", "kotyogo", "gumidugo")),
        Complement("malts", "Malt for the brew"),
        Complement("hops", "Hops for the brew"),
    ),
    "sugars-extracts": (
        Complement("yeast", "Yeast for the brew"),
        Complement("hops", "Hops for the brew"),
    ),
    "additives": (
        Complement("yeast", "Yeast for the brew"),
    ),
    "water-treatment": (
        Complement("ph-testing", "Check the mash pH"),
        Complement("malts", "Malt for the brew"),
    ),
    "beer-kits": (
        Complement("yeast", "Fresh yeast for the kit"),
        Complement("fermenters", "A fermenter for the kit"),
        Complement("sugars-extracts", "Brewing sugar or extract"),
        _SANITISE,
        Complement("caps-closures", "Caps for bottling"),
    ),
    # Brewing
    "brewing-systems": (
        Complement("brewing-accessories", "Parts and accessories for it", same=("family",)),
        Complement("wort-chilling", "Chill the wort"),
        Complement("milling", "Crush the malt"),
        Complement("cleaners-sanitisers", "Clean it after the brew day"),
        Complement("thermometers", "Check the mash temperature"),
    ),
    "brewing-accessories": (
        Complement("brewing-systems", "The system it fits", same=("family",)),
        Complement("cleaners-sanitisers", "Clean it after the brew day"),
    ),
    "milling": (
        Complement("malts", "Malt to crush"),
    ),
    "mashing-lautering": (
        Complement("thermometers", "Check the mash temperature"),
        Complement("milling", "Crush the malt"),
        Complement("ph-testing", "Check the mash pH"),
    ),
    "wort-chilling": (
        Complement("hoses", "Water hose for the chiller"),
        Complement("clamps-tools", "Hose clamps"),
        Complement("thermometers", "Check the wort temperature"),
        Complement("pumps", "Pump the wort through"),
    ),
    "pumps": (
        Complement("hoses", "Hose for the pump"),
        Complement("camlock", "Quick camlock connections"),
        Complement("tri-clamp", "Tri-clamp connections"),
    ),
    "starter-kits": (
        Complement("beer-kits", "A first beer kit"),
        _SANITISE,
        Complement("gravity", "Read the gravity"),
    ),
    # Fermentation
    "fermenters": (
        Complement("fermenter-accessories", "Parts and accessories for it", same=("family",)),
        Complement("gravity", "Read the gravity"),
        Complement("thermometers", "Watch the fermentation temperature"),
        _SANITISE,
        Complement("temperature-control", "Keep the temperature steady"),
        Complement("pressure-fermentation", "Ferment under pressure", same=("family",)),
    ),
    "fermenter-accessories": (
        Complement("fermenters", "The fermenter it fits", same=("family",)),
        _SANITISE,
    ),
    "pressure-fermentation": (
        Complement("pressure-gauges", "Read the pressure"),
        Complement("gas-beer-lines", "Gas and beer line"),
        Complement("quick-connectors", "Line connectors"),
        Complement("fermenters", "A fermenter that takes pressure", same=("family",)),
    ),
    "temperature-control": (
        Complement("thermometers", "Check the temperature"),
        Complement("fermenters", "A fermenter to keep cool or warm"),
    ),
    # Measuring
    "gravity": (
        Complement("lab-equipment", "Test jar or cylinder"),
        Complement("thermometers", "Correct the reading for temperature"),
    ),
    "thermometers": (
        Complement("gravity", "Read the gravity"),
    ),
    "ph-testing": (
        Complement("water-treatment", "Salts and acids to adjust it"),
    ),
    "pressure-gauges": (
        Complement("co2-regulators", "Set the pressure"),
        Complement("pressure-fermentation", "Spunding valve"),
    ),
    "scales": (
        Complement("lab-equipment", "Measuring cups and cylinders"),
    ),
    "lab-equipment": (
        Complement("gravity", "Read the gravity"),
    ),
    # Cleaning
    "cleaners-sanitisers": (
        Complement("cleaning-tools", "Brushes and washers"),
    ),
    "cleaning-tools": (
        Complement("cleaners-sanitisers", "Cleaner and sanitiser"),
    ),
    # Bottling
    "bottle-fillers": (
        Complement("caps-closures", "Caps for the bottles"),
        Complement("cappers", "Cap the bottles"),
        Complement("bottles-cans", "Bottles to fill"),
        _SANITISE,
    ),
    "cappers": (
        Complement("caps-closures", "Caps that fit it", same=("cap",)),
        Complement("bottles-cans", "Bottles to cap"),
    ),
    "caps-closures": (
        Complement("cappers", "A capper for these caps", same=("cap",)),
        Complement("bottles-cans", "Bottles to cap"),
    ),
    "bottles-cans": (
        Complement("caps-closures", "Caps for the bottles"),
        Complement("cappers", "Cap the bottles"),
        Complement("bottle-fillers", "Fill the bottles"),
        Complement("cleaning-tools", "Bottle washer and brushes"),
    ),
    "racking": (
        Complement("hoses", "Tubing for the siphon"),
        _SANITISE,
    ),
    "filtration": (
        Complement("hoses", "Tubing for the filter"),
    ),
    # Kegging
    "kegs": (
        Complement("couplers", "Taps the keg", same=("keg-system",)),
        Complement("co2-regulators", "Sets the CO2 pressure", words=_REGULATOR),
        Complement("gas-beer-lines", "Gas and beer line"),
        Complement("seals", "Spare keg seals", words=_KEG_WORDS),
        Complement("keg-accessories", "Lids, posts and parts", same=("keg-system",)),
        Complement("cleaners-sanitisers", "Sanitise the keg before filling"),
    ),
    "keg-accessories": (
        Complement("kegs", "The keg it fits", same=("keg-system",)),
        Complement("seals", "Spare keg seals"),
    ),
    "couplers": (
        Complement("gas-beer-lines", "Gas and beer line", same=("line", "thread")),
        Complement("co2-regulators", "Sets the CO2 pressure"),
        Complement("taps", "A tap to pour from"),
        Complement("kegs", "A keg it taps", same=("keg-system",)),
        Complement("seals", "Spare seals"),
    ),
    "co2-regulators": (
        Complement("gas-beer-lines", "Gas line", same=("line",)),
        Complement("couplers", "Gas-side coupler or disconnect"),
        Complement("pressure-gauges", "Spare gauge"),
    ),
    "gas-beer-lines": (
        Complement("quick-connectors", "Connectors for this line", same=("line",)),
        Complement("couplers", "Coupler or disconnect", same=("thread",)),
        Complement("clamps-tools", "Hose clamps and a cutter"),
    ),
    "keg-fillers": (
        Complement("kegs", "A keg to fill"),
        Complement("co2-regulators", "Sets the CO2 pressure"),
    ),
    # Dispensing
    "taps": (
        Complement("couplers", "Coupler for the keg"),
        Complement("gas-beer-lines", "Beer line to the tap"),
        Complement("drip-trays", "Drip tray under the tap"),
        Complement("seals", "Spare tap seals"),
    ),
    "kegerators": (
        Complement("couplers", "Coupler for the keg"),
        Complement("co2-regulators", "Sets the CO2 pressure"),
        Complement("gas-beer-lines", "Gas and beer line"),
        Complement("kegs", "A keg to pour from"),
    ),
    "drip-trays": (
        Complement("taps", "A tap to pour from"),
    ),
    "glassware": (
        Complement("taps", "A tap to pour from"),
    ),
    # Fittings
    "tri-clamp": (
        Complement("tri-clamp", "Clamp or ferrule of the same size", same=("tc",)),
        Complement("seals", "Gasket of the same size", same=("tc",)),
        Complement("valves", "Valve of the same size", same=("tc",)),
    ),
    "camlock": (
        Complement("camlock", "The other half, same size", same=("thread",)),
        Complement("hoses", "Hose for it"),
        Complement("seals", "Spare camlock seals"),
    ),
    "quick-connectors": (
        Complement("gas-beer-lines", "Line that fits", same=("line",)),
        Complement("quick-connectors", "Other connectors for the same line", same=("line",)),
    ),
    "threaded-fittings": (
        Complement("seals", "Seals and gaskets"),
        Complement("threaded-fittings", "Fittings with the same thread", same=("thread",)),
    ),
    "valves": (
        Complement("tri-clamp", "Clamps and ferrules", same=("tc",)),
        Complement("seals", "Seals and gaskets", same=("tc",)),
    ),
    "hoses": (
        Complement("clamps-tools", "Hose clamps"),
        Complement("threaded-fittings", "Hose barbs and fittings"),
    ),
    "clamps-tools": (
        Complement("hoses", "Hose to clamp"),
    ),
    # Seals and parts
    "seals": (
        Complement("tri-clamp", "Clamp of the same size", same=("tc",)),
        Complement("cleaners-sanitisers", "Keep seals clean and lubricated"),
    ),
    "spare-parts": (
        Complement("seals", "Seals and gaskets"),
    ),
    "soda-cold-brew": (
        Complement("co2-regulators", "CO2 for the bubbles"),
    ),
}

# "family" in ``same`` means the product's own family tags (FermZilla,
# BrewZilla ...).
_FAMILY = "family"


def _wanted_groups(same: Iterable[str]) -> Tuple[FrozenSet[str], ...]:
    groups = []
    for key in same:
        groups.append(FAMILY_TAGS if key == _FAMILY else SIZE_GROUPS[key])
    return tuple(groups)


def fit(complement: Complement, product_tags: FrozenSet[str],
        candidate_tags: FrozenSet[str]) -> Optional[Tuple[str, ...]]:
    """Whether a candidate fits the product for this link, and the tags they
    share that say so. ``None`` when the link asks for the same size or
    system, the product has one, and the candidate has another (a 2"
    clamp for a 1.5" ferrule). A product without such a tag takes any."""
    shared = tuple(sorted((product_tags & candidate_tags) & FIT_TAGS))
    for group in _wanted_groups(complement.same):
        mine = product_tags & group
        if not mine:
            continue
        if not (candidate_tags & mine):
            return None
    return shared


def reason_line(complement: Complement, shared: Iterable[str]) -> str:
    """The one line the page prints: the link's reason, and what it fits."""
    shared = list(shared)
    if any(t.startswith("tc-") for t in shared):
        # '1.5" tri-clamp' already says tri-clamp.
        shared = [t for t in shared if t != "tri-clamp"]
    fits = [TAG_LABELS.get(t, t) for t in shared]
    if not fits:
        return complement.reason
    return f"{complement.reason} · fits {', '.join(fits[:2])}"


# Spare parts and seals: right when the link asks for them, but not the
# product to suggest as "a coupler" or "a regulator".
_PART_WORDS = (
    "tesnen", "o kruz", "o krouz", "o ring", "gasket", "seal$", "seals$", "tomites", "nahradn",
    "nahradni", "replacement", "spare", "bateri", "battery", "nozick", "pot tartaly", "zaslepk",
    "zaslepl", "nalepk", "sticker",
)
_PART_KINDS = frozenset({
    "seals", "spare-parts", "keg-accessories", "fermenter-accessories", "brewing-accessories",
})


def words_ok(complement: Complement, name: Optional[str]) -> bool:
    """Whether a candidate's name has the words the link asks for, if any."""
    return not complement.words or has_stem(normalise(name), complement.words)


# Wine, cider and spirits: not what a beer product's suggestions should lead with.
_OFF_WORDS = ("cider", "wine", "vino", "vinn", "mead", "medovin", "kombucha", "destil", "palenk",
              "*borelesz", "*palinka")


def typical(complement: Complement, name: Optional[str], subcategory: Optional[str]) -> bool:
    """Whether a candidate is a typical one of its kind: not a seal or a
    spare (unless the link is for those), and not a product whose own name
    says it is another kind (a gland fitting the shop lists under couplers).
    An untypical one is still suggested, after the typical ones."""
    text = normalise(name)
    if complement.subcategory not in _PART_KINDS and has_stem(text, _PART_WORDS):
        return False
    if has_stem(text, _OFF_WORDS):
        return False
    named = classify_name(name)
    return named is None or named == subcategory


def complements_of(subcategory: Optional[str]) -> Tuple[Complement, ...]:
    return COMPLEMENTS.get(subcategory or "", ())


def _check() -> None:
    """Every link names a real subcategory (a typo would silently match
    nothing). Run at import, so a test or the app fails at once."""
    for source, links in COMPLEMENTS.items():
        assert source in SUBCATEGORY_PARENT, source
        for link in links:
            assert link.subcategory in SUBCATEGORY_PARENT, (source, link.subcategory)
            for key in link.same:
                assert key == _FAMILY or key in SIZE_GROUPS, (source, key)


_check()
