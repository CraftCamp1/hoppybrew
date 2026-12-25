"""Which ingredient a name means, and what can stand in for it.

``equivalents.json`` is the table: groups of products that are the same thing
from different makers, with the words shops use for them in several languages,
and the swaps between groups with how much of the other one to use. It is part
of the app: no database rows, no network, no AI.

Three rules came out of trying it on real recipes and shop lists:

- **Maker and product before single words.** "Aroma", "amber" and "Cara Gold"
  mean different malts at different maltsters.
- **The name before the colour.** Many programs store dark malts about a third
  too pale (degrees Lovibond times 1.97, where the maltsters use about 2.65),
  so a colour only decides between names that fit equally well.
- **A yeast's code before its name**, and the longest hop name first:
  "Styrian Golding Celeia" is not "Styrian Golding".
"""

from __future__ import annotations

import html
import json
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

DATA_FILE = Path(__file__).with_name("equivalents.json")

FERMENTABLE, HOP, YEAST, MISC = "fermentable", "hop", "yeast", "misc"
_SECTIONS = {FERMENTABLE: "fermentables", HOP: "hops", YEAST: "yeasts", MISC: "miscs"}

#: How well something replaces the original, best first.
FITS = ("same", "close", "makeshift")

# Words that say nothing about which malt it is.
_MALT_NOISE = {
    "malt", "malts", "malting", "maltings", "malted", "malz", "type", "typ", "tipusu", "chateau", "md",
    "mout", "grain", "grains",
}
# "Ale malt" may be found in "Best Ale Malt", but not in "Cherry Ale".
_SAYS_MALT = re.compile(r"mal[tz]|slad|malat|mout")
# "Caramunich II" is "Caramunich 2"; an "I" counts only after one of these.
_ROMAN = {"ii": "2", "iii": "3"}
_NUMBERED = {"caramunch", "caramunich", "munich", "munch", "munchner", "carafa"}
# Malt extract carries the name of the malt it was made from.
_EXTRACT = re.compile(
    r"spray ?malt|malt ?extract|extract malt|mal[tz]extra[ck]t"
    r"|sladovy vyta[zs]ok|sladovy vytazek|malatakivonat|moutextract"
)
_DRY = re.compile(r"spray|dry|dried|trocken|droog|susen|szaraz|porit")
_NOT_PLAIN = re.compile(
    r"\b(hopped|wheat|weizen|hefeweizen|oat|munich|vienna|amber|dark|dunkel|black|rauch|maris|maibock|octoberbeer|"
    r"medium|tmavy)\b"
)
# "1.4 L" of syrup is a pack, "Caramel 40L" is a colour in degrees Lovibond,
# and "for 20 l" is the size of a kit.
_PACK = re.compile(r"\b\d+(?:[.,]\d+)?\s?(?:kg|g|gr|ml|l)\b", re.I)
_LOVIBOND = re.compile(r"\b(\d{2,3})(?:\s?L|l)\b")
_EBC_PER_LOVIBOND = 2.65
_EBC = (
    re.compile(r"(\d+(?:[.,]\d+)?)\s?[-\u2013]\s?(\d+(?:[.,]\d+)?)\s*EBC", re.I),
    re.compile(r"(\d+(?:[.,]\d+)?)\s*EBC", re.I),
    re.compile(r"EBC:?\s*(\d+(?:[.,]\d+)?)(?:\s?[-\u2013]\s?(\d+(?:[.,]\d+)?))?(?!\s*k?g)", re.I),
)
# Words for a caramel malt of any colour, and the groups they can mean.
_PLAIN_CARAMEL = {"caramel", "crystal", "karamell", "karamel", "karamelovy"}
_CARAMELS = (
    "cara-light", "caramel-50", "caramel-70", "caramel-100", "caramel-120", "caramel-150", "caramel-200", "cara-aroma",
)
# A kit is a whole beer, and carries the name of its hop or malt.
_KIT = re.compile(
    r"\b(kit|kits|beerkit|sada|suprava|keszlet|koncentrat\w*|suritmeny\w*|concentrate|recept\w*|"
    r"startpaket\w*|starterset|bierpakket\w*|brewkit)\b"
)


def norm(text: Optional[str]) -> str:
    """Lower case, no accents or signs, one space between words."""
    plain = html.unescape(text or "").replace("\u00df", "ss")
    plain = re.sub("[\u2122\u00ae\u00a9]", " ", plain)
    plain = unicodedata.normalize("NFKD", plain)
    plain = "".join(c for c in plain if not unicodedata.combining(c)).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain).split())


def _malt_words(text: str) -> List[str]:
    words: List[str] = []
    for word in norm(text).split():
        # German writes "Weizenmalz" and "Weizen Malz".
        if word.endswith("malz") and len(word) > 6:
            word = word[:-4]
        word = _ROMAN.get(word, word)
        if word == "i" and words and words[-1] in _NUMBERED:
            word = "1"
        if word not in _MALT_NOISE:
            words.append(word)
    return words


def ebc_in(text: Optional[str]) -> Optional[float]:
    """The colour written in a product's name, the middle of a range."""
    for pattern in _EBC:
        found = pattern.search(text or "")
        if found:
            numbers = [float(n.replace(",", ".")) for n in found.groups() if n]
            return sum(numbers) / len(numbers)
    return None


def is_kit(name: Optional[str]) -> bool:
    """A beer kit or a recipe pack: never an ingredient."""
    return bool(_KIT.search(norm(name)))


@dataclass(frozen=True)
class Match:
    """The group a name belongs to."""

    key: str
    #: ``same`` or ``close``: how near this product is to the rest of its group.
    fit: str = "same"
    #: False when only some of the words agreed.
    sure: bool = True


@lru_cache(maxsize=1)
def table() -> Dict[str, List[dict]]:
    with DATA_FILE.open(encoding="utf-8") as file:
        return json.load(file)


@lru_cache(maxsize=None)
def _by_key(kind: str) -> Dict[str, dict]:
    return {group["key"]: group for group in table()[_SECTIONS[kind]]}


def group(kind: str, key: Optional[str]) -> Optional[dict]:
    """One group of the table, or None."""
    return _by_key(kind).get(key or "") if kind in _SECTIONS else None


# --- Fermentables -------------------------------------------------------------


@dataclass(frozen=True)
class _Words:
    """One name of a group, ready to compare."""

    group: str
    words: Tuple[str, ...]
    whole: frozenset
    maker: str = ""
    ebc: Optional[float] = None
    fit: str = "same"
    #: The name says "malt" next to a word as plain as "ale" or "red".
    needs_malt: bool = False


@lru_cache(maxsize=1)
def _malt_index() -> Tuple[List[_Words], List[_Words], List[str]]:
    products, names, makers = [], [], set()
    for entry in table()["fermentables"]:
        for maker, name, ebc, fit in entry["members"]:
            # A brand that is also the word for the thing says nothing.
            maker = "generic" if maker == "Candi Syrup" else maker
            words = _malt_words(name)
            if words:
                products.append(_Words(entry["key"], tuple(sorted(words)), frozenset(words), norm(maker), ebc, fit))
                makers.add(norm(maker))
        for name in entry["words"]:
            words = _malt_words(name)
            if words:
                plain = len(words) == 1 and norm(name) != words[0] and bool(_SAYS_MALT.search(norm(name)))
                names.append(_Words(entry["key"], tuple(sorted(words)), frozenset(words), needs_malt=plain))
    makers -= {"generic"}
    return products, names, sorted(makers, key=len, reverse=True)


def _maker_in(maker: Optional[str], name: str) -> str:
    """The maltster, from its own field or from the start of the name."""
    _, _, makers = _malt_index()
    for text in (norm(maker), norm(name)):
        for known in makers:
            first = known.split()[0] if known != "the swaen" else "swaen"
            if first in text.replace("best malz", "bestmalz").split():
                return known
    return ""


def _colour_distance(lo: float, hi: float, ebc: Optional[float]) -> float:
    if ebc is None:
        return 0.0
    # A dark malt may be stored a third too pale: see the module docstring.
    readings = (ebc, ebc * 1.345) if ebc > 25 else (ebc,)
    return min(max(lo - one, one - hi, 0) / max(hi, 5) for one in readings)


def _match_extract(name: str) -> Optional[Match]:
    plain = norm(name)
    if not _EXTRACT.search(plain):
        return None
    return Match("extract-dry" if _DRY.search(plain) else "extract-liquid", sure=not _NOT_PLAIN.search(plain))


def _caramel_of(words: Iterable[str], ebc: Optional[float]) -> Optional[Match]:
    """A malt called only "caramel" or "crystal": the colour says which one."""
    names = set(words) - {"slad"}
    if ebc is None or not names or not names <= _PLAIN_CARAMEL:
        return None
    groups = _by_key(FERMENTABLE)
    key = min(_CARAMELS, key=lambda one: abs(sum(groups[one]["ebc"]) / 2 - ebc))
    return Match(key, sure=_colour_distance(*groups[key]["ebc"], ebc) <= 0.5)


def _match_fermentable(name: str, maker: Optional[str], ebc: Optional[float]) -> Optional[Match]:
    extract = _match_extract(name)
    if extract:
        return extract
    products, names, _ = _malt_index()
    says_malt = bool(_SAYS_MALT.search(norm(name)))
    known_maker = _maker_in(maker, name)
    lovibond = _LOVIBOND.search(name)
    if lovibond:
        name = _LOVIBOND.sub(" ", name)
        written = float(lovibond.group(1)) * _EBC_PER_LOVIBOND
    plain = _PACK.sub(" ", re.sub(r"\(?\s*EBC[^)]*\)?|\d[\d,.\s\u2013-]*EBC", " ", name, flags=re.I))
    skip = set(known_maker.split()) | {"best", "slad", "maltings"} if known_maker else set()
    words = [word for word in _malt_words(plain) if word not in skip or word == "slad"]
    if not words:
        return None
    asked, whole = tuple(sorted(words)), frozenset(words)
    if lovibond:
        caramel = _caramel_of(whole, written)
        if caramel:
            return caramel
        ebc = written if ebc is None else ebc
    best: Dict[str, Tuple[float, str, float]] = {}

    def offer(key: str, points: float, fit: str, near: float) -> None:
        if points > best.get(key, (0, "", 0))[0]:
            best[key] = (points, fit, near)

    for product in products:
        if known_maker and product.maker != known_maker:
            continue
        if not known_maker and product.maker != "generic":
            continue
        near = abs(product.ebc - ebc) if ebc is not None and product.ebc is not None else 999.0
        if product.words == asked:
            offer(product.group, 100, product.fit, near)
        elif known_maker and whole <= product.whole:
            offer(product.group, 80, product.fit, near)
        elif known_maker and product.whole <= whole:
            offer(product.group, 60 + 5 * len(product.whole), product.fit, near)
    for entry in names:
        if entry.words == asked:
            offer(entry.group, 70, "same", 999.0)
        elif entry.whole <= whole and (says_malt or not entry.needs_malt):
            offer(entry.group, 40 + 5 * len(entry.whole), "same", 999.0)
    if not best:
        return _caramel_of(whole, ebc)
    groups = _by_key(FERMENTABLE)

    def score(item) -> Tuple[float, float, float]:
        key, (points, _fit, near) = item
        away = _colour_distance(*groups[key]["ebc"], ebc)
        return points - min(away, 3) * 12, -away, -near

    key, (points, fit, _near) = max(best.items(), key=score)
    away = _colour_distance(*groups[key]["ebc"], ebc)
    return Match(key, fit, sure=points >= 45 and away <= 0.5)


# --- Hops, yeasts and the rest ---------------------------------------------------

Finder = Callable[[str], Optional[str]]


def _finder(entries: Iterable[Tuple[str, Iterable[str]]]) -> Finder:
    """The longest known name that stands in a text as whole words."""
    known: Dict[str, str] = {}
    for key, names in entries:
        for name in names:
            if norm(name):
                known.setdefault(norm(name), key)
    if not known:
        return lambda text: None
    longest_first = sorted(known, key=len, reverse=True)
    pattern = re.compile(r"(?<![a-z0-9])(?:" + "|".join(map(re.escape, longest_first)) + r")(?![a-z0-9])")

    def find(text: str) -> Optional[str]:
        found = pattern.findall(norm(text))
        return known[max(found, key=len)] if found else None

    return find


@lru_cache(maxsize=1)
def _hop_finder() -> Finder:
    return _finder((hop["key"], [hop["name"], *hop["aliases"]]) for hop in table()["hops"])


@lru_cache(maxsize=1)
def _misc_finder() -> Finder:
    return _finder((misc["key"], misc["words"]) for misc in table()["miscs"])


_YEAST_MAKERS = {
    "white", "wyeast", "fermentis", "lallemand", "lalbrew", "wildbrew", "mangrove", "whc", "pinnacle", "kveik",
    "omega", "imperial", "angel", "brewferm", "bootleg", "brewmaster", "safale", "saflager", "safbrew", "essential",
    "norwegian",
}
_OWN_BRAND = ("lalbrew", "wildbrew", "safale", "saflager", "safbrew", "essential")


@lru_cache(maxsize=1)
def _yeast_finders() -> Tuple[Finder, Finder, Finder]:
    codes, names, bare = [], [], []
    for yeast in table()["yeasts"]:
        for one in yeast["members"]:
            code = norm(one["code"])
            (codes if re.search(r"\d", code) else bare).append((yeast["key"], [code]))
            branded = one["name"].lower().startswith(_OWN_BRAND)
            names.append((yeast["key"], [*one["match"], one["name"] if branded else f"{one['maker']} {one['name']}"]))
    return _finder(codes), _finder(names), _finder(bare)


def _match_yeast(name: str, maker: Optional[str], code: Optional[str]) -> Optional[Match]:
    by_code, by_name, by_word = _yeast_finders()
    text = " ".join(part for part in (maker, code, name) if part)
    # "WLP530-O" is the organic WLP530, and "Voss(TM)" is glued in some shops.
    plain = re.sub(r"\b(wlp ?\d+) o\b", r"\1", norm(text))
    key = (by_code(norm(code)) if code else None) or by_code(plain) or by_name(text) or by_name(name)
    if key is None and _YEAST_MAKERS & set(plain.split()):
        key = by_word(plain)
    return Match(key) if key else None


def classify(
    kind: str,
    name: Optional[str],
    *,
    maker: Optional[str] = None,
    ebc: Optional[float] = None,
    code: Optional[str] = None,
) -> Optional[Match]:
    """The group ``name`` belongs to, or None when the table does not know it."""
    if not name or not name.strip():
        return None
    if kind == FERMENTABLE:
        return _match_fermentable(name, maker, ebc if ebc is not None else ebc_in(name))
    if kind == HOP:
        key = _hop_finder()(re.sub(r"([A-Za-z])(\d+ ?k?g)\b", r"\1 \2", name))
        return Match(key) if key else None
    if kind == YEAST:
        return _match_yeast(name, maker, code)
    if kind == MISC:
        key = _misc_finder()(name)
        return Match(key) if key else None
    return None


# One page for every caramel malt of a maltster, the colour chosen when ordering.
_ANY_CARAMEL = frozenset({"slady karamelove", "karamelove slady", "karamelove slady viking malt"})
_CARAMEL_RANGE = ("cara-light", "caramel-50", "caramel-100", "caramel-150", "caramel-200", "special-b", "cara-aroma")


def classify_product(kind: str, name: Optional[str], *, maker: Optional[str] = None) -> List[Match]:
    """Every group a shop's product can be: one, none, or a whole range."""
    if kind == FERMENTABLE and norm(name) in _ANY_CARAMEL:
        return [Match(key) for key in _CARAMEL_RANGE]
    found = classify(kind, name, maker=maker)
    return [found] if found else []


def swaps(kind: str, key: str) -> List[dict]:
    """What can replace a group: ``{key, fit, factor, note}``, the best first.

    ``with`` is a second ingredient that goes with it: white sugar and a little
    dark caramel malt together stand in for candi syrup.
    """
    entry = group(kind, key)
    if entry is None:
        return []
    found = [{"factor": 1.0, **swap} for swap in entry["swaps"]]
    return sorted(found, key=lambda swap: FITS.index(swap["fit"]))
