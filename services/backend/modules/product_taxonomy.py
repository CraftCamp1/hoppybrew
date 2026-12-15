"""Our own product categories and tags for the supplier catalogue (#711).

``supplier_products.category`` is coarse (fermentable, hop, yeast, misc,
equipment, other) and other code relies on it, so it stays as it is. This
module adds a finer, shop-like layer on top:

* **A two-level tree** (``TREE``): a category such as *Kegging* with
  subcategories such as *Kegs*, *Couplers*, *CO2 & regulators*. Every
  subcategory key is unique across the tree, so a subcategory alone names
  its place.
* **Classification** (``classify``) of one product from the shop's own
  category path (``product_data.shop_category_path``: Slovak, Czech,
  Hungarian, English or Dutch), its name, and the coarse category:

  1. The path is read from its deepest section up. A section such as
     "Príslušenstvo" (accessories) or "Pre sudy a kyvety" (for kegs) says
     nothing on its own, so the section above decides, as the accessories
     of that thing.
  2. A *specific* path section (hops, kegs, couplers, thermometers...)
     decides. A *broad* one (a shop's "Accessories", "Bottle fillers",
     "Connecting material", another shop's "Other") lets the product name
     choose first, and is the answer only when the name says nothing.
  3. Without a path, the name; then the coarse category (a hop row is
     *Hops*); then *Other*.

* **Tags** (``extract_tags``): connector systems and sizes that cut across
  categories (1.5" tri-clamp, ball lock, the keg coupler types, 8 mm line,
  1/2" thread, CO2 bottle threads), the gas, pressure, stainless, and the
  product families accessories are made for (FermZilla, Nukatap...).

Matching is on text with the accents taken off and lower-cased ("Kvasné
nádoby" reads "kvasne nadoby"), at the start of a word: "sud" finds "sudy"
but not "zasuvka". A stem ending in ``$`` must be the whole word ("ph$").
A space in a stem matches the rest of a word and the gap after it, so
"kvasn nadob" finds "kvasné nádoby" and "kvasných nádob".

Pure functions; no database, no FastAPI. ``CLASSIFIER_VERSION`` goes up
whenever the rules change, so stored rows can be classified again.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

CLASSIFIER_VERSION = 1

# ----------------------------------------------------------------------
# The tree
# ----------------------------------------------------------------------


@dataclass(frozen=True)
class Subcategory:
    key: str
    label: str


@dataclass(frozen=True)
class Category:
    key: str
    label: str
    subcategories: Tuple[Subcategory, ...]


def _cat(key: str, label: str, *subs: Tuple[str, str]) -> Category:
    return Category(key, label, tuple(Subcategory(k, v) for k, v in subs))


TREE: Tuple[Category, ...] = (
    _cat(
        "ingredients", "Ingredients",
        ("malts", "Malts & grains"),
        ("hops", "Hops"),
        ("yeast", "Yeast & bacteria"),
        ("sugars-extracts", "Sugars & extracts"),
        ("additives", "Additives & finings"),
        ("water-treatment", "Water treatment"),
        ("beer-kits", "Beer kits & recipes"),
    ),
    _cat(
        "brewing", "Brewing",
        ("brewing-systems", "Kettles & brewing systems"),
        ("brewing-accessories", "Brewing system parts & accessories"),
        ("milling", "Milling"),
        ("mashing-lautering", "Mashing & lautering"),
        ("wort-chilling", "Wort chilling"),
        ("pumps", "Pumps"),
        ("starter-kits", "Starter kits"),
    ),
    _cat(
        "fermentation", "Fermentation",
        ("fermenters", "Fermenters"),
        ("fermenter-accessories", "Fermenter accessories"),
        ("pressure-fermentation", "Pressure fermentation & spunding"),
        ("temperature-control", "Temperature control"),
    ),
    _cat(
        "measuring", "Measuring",
        ("gravity", "Hydrometers, refractometers & sensors"),
        ("thermometers", "Thermometers"),
        ("ph-testing", "pH & acidity"),
        ("pressure-gauges", "Pressure gauges"),
        ("scales", "Scales"),
        ("lab-equipment", "Measuring cups & lab glass"),
    ),
    _cat(
        "cleaning", "Cleaning & sanitising",
        ("cleaners-sanitisers", "Cleaners & sanitisers"),
        ("cleaning-tools", "Brushes, washers & cleaning kits"),
    ),
    _cat(
        "bottling", "Bottling",
        ("bottle-fillers", "Bottle & can fillers"),
        ("cappers", "Cappers & corkers"),
        ("caps-closures", "Caps, corks & closures"),
        ("bottles-cans", "Bottles, cans & growlers"),
        ("racking", "Siphons & racking"),
        ("filtration", "Filtering"),
    ),
    _cat(
        "kegging", "Kegging",
        ("kegs", "Kegs & mini kegs"),
        ("keg-accessories", "Keg lids, posts & parts"),
        ("couplers", "Couplers & disconnects"),
        ("co2-regulators", "CO2, gas & regulators"),
        ("gas-beer-lines", "Gas & beer lines"),
        ("keg-fillers", "Keg filling & carbonating"),
    ),
    _cat(
        "dispensing", "Dispensing",
        ("taps", "Taps, shanks & tap parts"),
        ("kegerators", "Kegerators, coolers & party taps"),
        ("drip-trays", "Drip trays"),
        ("glassware", "Glasses & jugs"),
    ),
    _cat(
        "fittings", "Fittings & hoses",
        ("tri-clamp", "Tri-clamp"),
        ("camlock", "Camlock"),
        ("quick-connectors", "Push-in & quick connectors"),
        ("threaded-fittings", "Threaded fittings & adapters"),
        ("valves", "Ball valves & check valves"),
        ("hoses", "Hoses & tubing"),
        ("clamps-tools", "Hose clamps, insulation & tools"),
    ),
    _cat(
        "seals-parts", "Seals & spare parts",
        ("seals", "O-rings & gaskets"),
        ("spare-parts", "Spare parts"),
    ),
    _cat(
        "other", "Other",
        ("gifts", "Gift vouchers & gifts"),
        ("books-courses", "Books & courses"),
        ("soda-cold-brew", "Soda & cold brew"),
        ("wine-cider-crafts", "Wine, cider & other crafts"),
        ("other-misc", "Everything else"),
    ),
)

CATEGORY_LABELS: Dict[str, str] = {c.key: c.label for c in TREE}
SUBCATEGORY_LABELS: Dict[str, str] = {s.key: s.label for c in TREE for s in c.subcategories}
SUBCATEGORY_PARENT: Dict[str, str] = {s.key: c.key for c in TREE for s in c.subcategories}
FALLBACK_SUBCATEGORY = "other-misc"

# The coarse category's subcategory when nothing else says.
_COARSE_FALLBACK = {
    "hop": "hops",
    "yeast": "yeast",
    "fermentable": "malts",
    "misc": "additives",
}
_INGREDIENT_COARSE = frozenset({"hop", "yeast", "fermentable", "misc"})
# A specific path section still lets the name move a product to one of
# these: a keg lid in a shop's "Kegs" is a keg part.
_PATH_REFINEMENTS = {
    "kegs": frozenset({"keg-accessories", "keg-fillers", "seals"}),
    "fermenters": frozenset({"fermenter-accessories", "temperature-control"}),
}

# Words that make a product a part of a thing once its section or name says
# it is that thing: a Conicus jacket, caster or sight glass is a fermenter's
# accessory. Not name rules of their own: a BrewZilla's jacket is a brewing
# system's part.
_PATH_PART_RULES = {
    "fermenters": (
        (("spiralov chladic", "chladiaca spiral"), "temperature-control"),
        (("izolacn plast", "koliesk", "nohy", "priezor", "fixacn dosk"), "fermenter-accessories"),
    ),
}

# ----------------------------------------------------------------------
# Text
# ----------------------------------------------------------------------

_QUOTES = str.maketrans({
    "″": '"', "”": '"', "“": '"', "„": '"', "‶": '"',
    "’": "'", "‘": "'", "´": "'", "′": "'",
    "–": "-", "—": "-", "×": "x", "Ø": "o", "ø": "o",
})


def strip_accents(text: str) -> str:
    """``kvasné nádoby`` for ``Kvasné nádoby``; ``hőmérő`` reads ``homero``."""
    decomposed = unicodedata.normalize("NFKD", (text or "").translate(_QUOTES))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower()


def normalise(text: Optional[str]) -> str:
    """Accent-free, lower case, words separated by single spaces."""
    plain = strip_accents(text or "")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain).split())


@lru_cache(maxsize=None)
def _stem_pattern(stem: str) -> "re.Pattern[str]":
    anywhere = stem.startswith("*")
    whole = stem.endswith("$")
    body = stem.strip("*$")
    parts = [re.escape(p) for p in body.split(" ") if p]
    pattern = r"[a-z0-9]*\s+".join(parts)
    start = "" if anywhere else r"(?<![a-z0-9])"
    return re.compile(start + pattern + (r"(?![a-z0-9])" if whole else ""))


def has_stem(text: str, stems: Iterable[str]) -> bool:
    """Whether the normalised ``text`` has one of ``stems`` at a word start
    (anywhere in a word for a stem starting ``*``: Hungarian compounds such
    as "sörélesztők", beer yeasts)."""
    return any(_stem_pattern(stem).search(text) for stem in stems)


# ----------------------------------------------------------------------
# Shop category paths
# ----------------------------------------------------------------------

# A path section that names no thing of its own: the section above decides.
_GENERIC_SECTION = (
    "prislusenstv", "prislusenstvi", "accessor", "kiegeszit", "ostatn", "other$",
    "others$", "various", "egyeb", "servisn material", "sady$",
    "produkt$", "products$", "info$", "brand$", "akcni", "akcne", "zostavy$",
    "sestavy$", "content$", "equipment$", "other equipment",
)
# "Pre sudy a kyvety", "Pro narážeč", "For kegs": accessories for the thing above.
_FOR_PREFIX = re.compile(r"^(pre|pro|for|voor|fur)\s")

# The subcategory accessories of a thing belong to, when a generic section
# sits under it ("Minipivovary > Príslušenstvo").
_ACCESSORY_OF = {
    "brewing-systems": "brewing-accessories",
    "fermenters": "fermenter-accessories",
    "kegs": "keg-accessories",
}

# (stems, subcategory, specific). The first rule with a stem in the section
# wins, so the more particular rules come first. "specific": the section
# decides over the product name.
_PATH_RULES: Tuple[Tuple[Tuple[str, ...], str, bool], ...] = (
    # --- Other, first: these words otherwise read as equipment
    (("darcek", "darkov", "poukaz", "voucher", "gift", "ajandek", "utalvany"), "gifts", True),
    (("book", "kniha", "knihy", "konyv", "magazine", "workshop", "event", "kurz", "gepberles"),
     "books-courses", True),
    (("nitro cold brew", "cold brew", "sodov", "sodabar", "post mix", "vyrobnik"), "soda-cold-brew", True),
    (("vyroba vina", "vino$", "vina$", "wine", "*boraszat", "bor$", "cider", "almabor", "must",
      "destil", "desztill", "palink", "liker", "distill", "cheese", "pizza", "food fermentation", "zavaran",
      "peeler", "press", "lisy", "sealing wax", "vosk", "foil spinner", "foliovac", "pasteur"),
     "wine-cider-crafts", True),
    (("poplatk", "grilov"), "other-misc", True),
    (("steam generator",), "cleaning-tools", True),
    (("glove", "protective"), "brewing-accessories", True),
    (("labeller", "etiket"), "bottles-cans", True),
    (("lids$",), "fermenter-accessories", False),
    # --- Seals before everything that names what they seal
    (("tesnen", "tesneni", "o krouz", "o kruz", "tomites", "gasket", "seals$", "o ring"), "seals", True),
    # --- Kits
    (("starter kit", "*kezdokeszlet", "startovac", "zaciatocn"), "starter-kits", True),
    (("extract beer kit", "beer kit", "all grain kit", "ingredient kit", "sady na vyrobu piva",
      "receptur", "recept", "*malatacsomag", "*suritmeny", "sorfozo csomag"), "beer-kits", True),
    # --- Shops' top-level sections that cover several of ours
    (("tisztitas meres",), "cleaners-sanitisers", False),
    (("sorcsapolas", "keg technika"), "kegerators", False),
    (("palackozas",), "bottle-fillers", False),
    # --- Fermentation (before kegs: "Príslušenstvo kvasných nádob")
    (("hradiac", "hradic", "spunding", "nyomas alatti", "tlakove kvas", "pressure ferment"),
     "pressure-fermentation", True),
    (("homerseklet szabalyoz", "*glikol", "temperature control", "termostat", "cooling unit",
      "warming plate", "heating"), "temperature-control", True),
    (("prislusenstvo kvasn", "prislusenstvi kvasn", "fermenter accessor", "kvasn ventil",
      "kvasiac ventil", "airlock", "bungs", "wort aeration"), "fermenter-accessories", False),
    (("kvasn nadob", "kvasne nadrz", "fermentacne nadrz", "fermentation vessel", "*erjeszto",
      "fermenter", "fermentor", "nerezove nadrz", "plastove nadob", "bucket", "transportation vessel",
      "demizon"), "fermenters", True),
    # --- Brewing equipment named after an ingredient ("Mlyny na slad", "Malátaroppantók")
    (("srot", "mlyn", "mill", "malom", "*daralo", "*roppanto", "crusher", "molen"), "milling", True),
    (("sorfozo ust",), "brewing-systems", True),
    (("scedz", "scez", "lauter", "cefrez", "rmut", "mash", "filter bottom", "*maslokad"),
     "mashing-lautering", True),
    (("sacky na chmel", "hop bag", "hop spider"), "brewing-accessories", True),
    # --- Ingredients
    (("ziviny", "nutrient", "tapanyag", "yeast nutri"), "additives", True),
    (("kvasink", "kvasnic", "*eleszto", "yeast", "bacteri", "kultur", "gist$"), "yeast", True),
    (("chmel", "*komlo", "hops$", "hop extract", "hopfen"), "hops", True),
    (("extracts aroma", "aroma"), "additives", True),
    (("*vizkezel", "water treatment", "uprava vody", "mineraln", "soli$", "salt", "brewing water",
      "deacidif"), "water-treatment", True),
    # "Fűszerek, cukrok és derítőszerek" (spices, sugars, finings): the name decides.
    (("*fuszer",), "additives", False),
    (("koncentrat", "concentrate", "extrakt", "extract", "kivonat", "cukr", "cukor", "sugar",
      "suiker", "dextroz", "candi", "kandiz"), "sugars-extracts", True),
    (("slad$", "slady$", "sladu$", "sladov", "*malat", "malts$", "malt$", "mout$", "*pelyh", "flakes",
      "vlock", "adjunct"), "malts", True),
    (("enzym", "clarif", "*deritoszer", "*fuszer", "spice", "herb", "bylin", "oak chip", "dubov",
      "acids$", "kyselin", "tannin", "activated carbon", "additive", "prisad", "adalek", "toevoeg"),
     "additives", True),
    # --- Brewing
    (("chladenie mladiny", "chlazeni mladiny", "chladic smyck", "chladici smyck", "wort chill",
      "chilling"), "wort-chilling", True),
    # "Sörléhűtők és szivattyúk": wort chillers and pumps; the name tells which.
    (("*sorlehuto",), "wort-chilling", False),
    (("cerpad", "pump", "*szivatty"), "pumps", True),
    (("*alkatresz",), "brewing-accessories", False),
    (("varn kotl", "varny$", "varne$", "kettle", "minipivovar", "mikropivovar", "brewhouse",
      "all in one", "automata sorfozo", "gas burner"), "brewing-systems", True),
    (("sorfozo gep", "pivovarnick zariaden", "pivovarnicke prislusenstvo", "varenie piva",
      "vareni piva", "vyroba piva", "sorfozes"), "brewing-systems", False),
    (("fermentation$", "erjesztes", "kvasenie a lezanie", "kvaseni a lezeni"), "fermenters", False),
    # --- Measuring
    (("hustomer", "cukromer", "densimeter", "hydrometer", "refrakto", "refract", "meranie hustoty",
      "*suruseg"), "gravity", True),
    (("teplomer", "thermometer", "*homero"), "thermometers", True),
    (("ph$", "ph measure", "acidity", "kyslost"), "ph-testing", True),
    (("manometr", "prutokomer", "*nyomasmero"), "pressure-gauges", True),
    (("vahy$", "vaha$", "scales$", "merleg"), "scales", True),
    (("graduated jug", "erlenmeyer", "pipett", "pipety", "test tube", "measuring glass", "measuring cup",
      "odmer", "alcohol measur", "meranie alkoholu", "liehomer", "banky$", "banka$", "laboratorne sklo"),
     "lab-equipment", True),
    (("meranie", "mereni", "meres", "*meroeszkoz", "muszer", "measur", "meraci", "laborator"),
     "lab-equipment", False),
    # --- Cleaning
    (("cistiac prostried", "pripravk", "prostriedk", "cleaning product", "*tisztitoszer",
      "*fertotlenitoszer"), "cleaners-sanitisers", True),
    (("kartac", "kefy", "kefa", "brush", "mycky", "*palackmos", "rinsing", "bottle drainer",
      "*szarito", "cistiace zariaden", "cip equipment", "cleaning of wooden"), "cleaning-tools", True),
    (("sanit", "cisten", "cistic", "cistiac", "clean", "tisztit", "fertotlenit"),
     "cleaners-sanitisers", False),
    # --- Fittings (before kegging: "Redukcie a Adaptéry", "Gulové Kohúty")
    (("gulov kohut", "kulov kohout", "uzaviraci kohout", "ball valve", "golyos", "spatne klapk",
      "zpetne klapk", "check valve"), "valves", True),
    (("couplers reduction",), "threaded-fittings", True),
    (("redukcn ventil", "redukcia zavitu", "redukce zavitu", "bombick", "tlakove flas", "tlakove lahv",
      "co2", "regulat", "rozdelovac", "rozdelovace", "kompresor", "nitrogen"), "co2-regulators", True),
    (("tlakovanie", "tlakovani"), "co2-regulators", False),
    (("camlock a clamp", "tri clamp", "clamp$"), "tri-clamp", False),
    (("camlock",), "camlock", True),
    (("rychlospoj", "duotight", "push in"), "quick-connectors", True),
    (("*gyorscsatlakoz",), "quick-connectors", False),
    (("hadic", "hose", "*tomlo", "tubing", "tubes$", "trubky", "trubice", "python"), "hoses", False),
    (("spony", "spona", "kluce", "kluc$", "naradi", "naradie", "izolac"), "clamps-tools", True),
    (("fiting", "fitink", "fitting", "matic", "vyvodk", "redukci", "redukce", "adapter", "zavit",
      "mosaz", "tubes valves", "sroubeni$"), "threaded-fittings", False),
    # --- Kegging
    (("narazac", "narazec", "coupler", "keg fej", "ball lock csatlakoz"), "couplers", True),
    (("ball lock jolly",), "couplers", False),
    (("plnick", "plnicky keg"), "bottle-fillers", False),
    (("keg$", "kegs$", "keg sud", "kyvet", "polykeg", "minikeg", "sudy$", "sudy a", "soudk",
      "hordo", "barrel", "kegging", "keg hordo"), "kegs", True),
    # --- Dispensing
    (("odkvapov", "odkapni", "drip tray", "*csepegtet"), "drip-trays", True),
    (("vycapn kohut", "vycepni kohout", "*sorcsap", "*csaptorony", "faucet", "taps$", "tap$",
      "sroben", "madla", "nahradne diely na vycapn", "kohoutk"), "taps", True),
    (("kegerator", "party pip", "kontaktn", "lindr", "pygmy", "stolove vycepni", "luxusni vycepni",
      "kompletn sestav", "kompletne zostav", "chladenie piva", "chlazeni piva"), "kegerators", True),
    (("vycapn zariaden", "vycepni zariz", "vycepni stojan", "beer dispensing", "*csapolo",
      "pipy a stojany", "vycapna technika"), "kegerators", False),
    (("kohout",), "taps", True),
    (("dzban", "jug$", "jugs$", "glass", "pohar", "kriglov"), "glassware", True),
    # --- Bottling
    (("protitlak", "*toltok", "*tolto", "*dobozolo", "filler", "plnenie flias", "plnicka", "plniac"),
     "bottle-fillers", True),
    (("zatkovac", "korkovac", "kapslovac", "uzatvarac", "corker", "capper", "*kupakolo"), "cappers", True),
    (("crown cap", "korunk", "*koronazar", "kupak", "dugo", "cork", "korok", "korky", "uzaver",
      "vrchnak", "zatky", "muselet", "flip top", "fliptop", "heat shrink", "pilfer", "aluminium cap",
      "bottle finish", "stuple"), "caps-closures", True),
    (("siphon", "sifon"), "racking", True),
    (("filter", "filtr", "*szuro", "*szures", "kieselguhr"), "filtration", True),
    (("flase", "flias", "flasa", "lahv", "*palack", "bottle", "growler", "cans$", "*uveg",
      "*doboz", "jars", "bag in box"), "bottles-cans", False),
    # --- Last: words that only say something when nothing else does.
    # "Náhradné diely na narážačov" are the couplers' (matched above).
    (("nahradn diel", "nahradni dil", "spare", "service material"), "spare-parts", False),
    (("chladenie", "chlazeni", "*hutes", "cooling", "chill"), "wort-chilling", False),
    (("spojovac", "kotoanyag"), "threaded-fittings", False),
    # Bare "Doplnky": brewing additives at one shop, serving accessories at another.
    (("doplnk",), "additives", False),
)


def _section_rule(section: str) -> Optional[Tuple[str, bool]]:
    for stems, sub, specific in _PATH_RULES:
        if has_stem(section, stems):
            return sub, specific
    return None


def _is_generic(section: str) -> bool:
    return has_stem(section, _GENERIC_SECTION) or bool(_FOR_PREFIX.match(section))


def classify_path(path: Optional[str]) -> Optional[Tuple[str, bool]]:
    """``(subcategory, specific)`` for a shop category path, or None.

    ``"Varenie piva > Kvasenie a ležanie > Kvasné nádoby"`` is
    ``("fermenters", True)``; ``"Varenie piva > Minipivovary >
    Príslušenstvo"`` is ``("brewing-accessories", False)``.

    From the deepest section up. A generic section ("Príslušenstvo", "Pre
    sudy a kyvety") hands over to the one above, as that thing's accessories.
    A broad section is kept, but a specific one above it in the same top
    category wins ("Rýchlospojky > So závitom" are quick connectors).
    """
    if not path or not str(path).strip():
        return None
    sections = [normalise(part) for part in re.split(r"\s*>\s*", str(path)) if part.strip()]
    accessory = False
    broad: Optional[str] = None
    for section in reversed(sections):
        if not section:
            continue
        rule = _section_rule(section)
        if _is_generic(section):
            if _FOR_PREFIX.match(section):
                accessory = True
                continue
            if rule is not None and rule[0] in _ACCESSORY_OF:
                return _ACCESSORY_OF[rule[0]], False
            if rule is not None and rule[1]:
                return rule
            accessory = True
            continue
        if rule is None:
            continue
        sub, specific = rule
        if accessory:
            if sub in _ACCESSORY_OF:
                return _ACCESSORY_OF[sub], False
            return sub, specific
        if specific:
            if broad is not None and SUBCATEGORY_PARENT[broad] != SUBCATEGORY_PARENT[sub]:
                return broad, False
            return sub, True
        if broad is None:
            broad = sub
    if broad is not None:
        return broad, False
    return None


# ----------------------------------------------------------------------
# Product names
# ----------------------------------------------------------------------

# Equipment and serving words in the shops' names, most particular first.
_NAME_RULES: Tuple[Tuple[Tuple[str, ...], str], ...] = (
    (("poukaz", "voucher", "gift card", "darcekov"), "gifts"),
    (("kniha", "book", "konyv"), "books-courses"),
    (("sealing wax", "cold brew", "coffee pack", "sodastream napln"), "soda-cold-brew"),
    # Sanitising tools before the things they clean.
    (("kefa", "kefka", "kefy", "brush", "kartac", "oplachovac", "fastwasher", "umyvack",
      "sanitacn sada", "sanitacn sud", "sanitacn adapter", "sanitacn balonik", "sanitacn gulick",
      "sanitacni kulick", "rozprasovac", "bucket blaster", "cip system", "cip rozpras", "cip rotor",
      "rozprasovaci rotor", "carboy washer", "cistic demizon"), "cleaning-tools"),
    (("chemipro", "trisani", "chemsan", "star san", "starsan", "oxi$", "perkarbon", "taed",
      "dezinfek", "sanitiser", "sanitizer", "habla", "pbw", "cleaner", "sanitacn prostried",
      "cistiac prostried", "vazelin", "brew grease", "szilikonzsir"), "cleaners-sanitisers"),
    # Seals.
    (("tesnen", "tesneni", "o kruzok", "o kruzky", "o krouz", "o ring", "gasket", "tomites",
      "seal$", "seals$"), "seals"),
    # Gauges and sensors before the things they are fitted to.
    (("manomet", "pressure gauge", "nyomasmero"), "pressure-gauges"),
    (("rapt pill", "tilt$", "ispindel", "graviator", "hustomer", "cukromer", "refrakto", "refract",
      "hydrometer", "densimeter", "saccharometer", "*fajsulymer"), "gravity"),
    (("jimk", "thermowell"), "fermenter-accessories"),
    (("teplomer", "thermometer", "homero", "teplotn sond"), "thermometers"),
    (("ph meter", "ph metr", "ph$ meter", "ph pap", "ph tester", "lakmus"), "ph-testing"),
    (("vaha$", "vahy$", "scale$", "merleg"), "scales"),
    (("odmerk", "odmern valc", "odmern valec", "erlenmeyer", "pipet", "liehomer", "alkoholmer", "kalkulack",
      "skaromierk", "measuring cup", "graduated", "*meroheng"), "lab-equipment"),
    # Pressure fermentation and temperature.
    (("hradiac", "hradic", "spunding", "spund$", "blowtie", "tlakovacia sada pre conicus",
      "tlakov kvas", "pressure kit", "tlakovacia sada fermzilla", "fermzilla tlakov"),
     "pressure-fermentation"),
    (("ferminator", "fercubator", "ohrievac pas", "heat belt", "heating pad", "heat mat",
      "temp controller", "temperature controller", "termostat", "inkbird", "glykol", "glycol",
      "chladiac box", "temp twister", "chladiac spiral", "spirala chladiac", "chladiaca ohrievacia"),
     "temperature-control"),
    (("hop bong", "dry hop", "vzorkov", "vzorkovac", "zbern nadob", "kvasn zatk", "fermentacn zatk",
      "kvasna zatka", "plavak"), "fermenter-accessories"),
    (("kluc$", "kluc ", "multitool", "kliest", "rezack"), "clamps-tools"),
    # Kegging.
    (("narazac", "narazec", "coupler", "disconnect", "spojka ball lock"), "couplers"),
    (("plnicka keg", "keg filler", "flow stopper", "saturator", "karbonizac",
      "karbonozac", "k syteniu", "carbonation cap",
      "soda carbonator", "carbonation stone", "*karboniz", "quickcarb"), "keg-fillers"),
    (("viecko kyvet", "viecko ku kyvet", "viecka kyvet", "uzaver kyvet", "uzavery kyvet",
      "ihla pre kyvet", "ihla plochy", "keg lid", "keg post", "dip tube", "ponorn trubic",
      "kluc na keg", "viecko minikeg", "viecko s uzavermi", "viecko s adapterom",
      "nozick viecka", "zatka na 5l", "zatka pre 5l", "zatka na sudok", "polykeg tlakovac",
      "pco38", "csere fedel", "keg fedel", "*keghez", "*hordohoz", "patronhuvely", "barszonyeg",
      "ajandekdoboz"), "keg-accessories"),
    (("redukcn ventil", "regulator tlaku", "co2 regulator", "gas regulator", "bombick", "tlakov flas",
      "co2 flas", "co2 bottle", "co2 cylinder", "rozdelovac tlaku", "holander", "sodastream",
      "probulb", "ochrann klietk", "drziak tlakov", "regulat"), "co2-regulators"),
    (("eva barrier", "evabarrier", "napojov hadic", "plynov hadic", "beer line", "gas line",
      "python", "hadica 8mm plyn", "vzduchov co2", "*sortomlo"), "gas-beer-lines"),
    (("minikeg", "mini keg", "kyveta", "kyvety", "polykeg", "polysud", "corny", "keg sud",
      "sudok", "keg 19", "keg 9", "growler"), "kegs"),
    # Dispensing.
    (("odkvapav", "odkvapov", "drip tray", "csepegtet"), "drip-trays"),
    (("kegerator", "party pip", "party pipa", "chladic piva", "vycapne zariaden", "vycapny stojan",
      "pygmy", "kontakt 40", "chladiaca doska"), "kegerators"),
    (("vycapn kohut", "vycapny kohut", "vycapna sada", "vycapnu sadu", "nukatap", "intertap",
      "beertap", "tap handle", "faucet", "*sorcsap", "sroben", "kompenzator", "madlo pre vycapn",
      "spicka stout", "spicka vycapn", "pipy$", "pipa$"), "taps"),
    (("dzban", "pohar", "glass$", "glasses", "krigl"), "glassware"),
    # Bottling.
    (("protitlak", "beer gun", "plnick", "stacac piva", "bottler", "cannular", "itap", "plnenie flias",
      "uzatvarack plechov", "can seamer", "bottle filler"), "bottle-fillers"),
    (("zatkovac", "capper", "corker"), "cappers"),
    (("pivne zatky", "korunk", "crown cap", "patentn uzaver", "flip top", "swing top", "kork",
      "zatka 1 2"), "caps-closures"),
    (("sifon", "siphon", "racking", "stacanie"), "racking"),
    (("filter", "filtr", "mesh", "sitko", "mikron"), "filtration"),
    (("flasa", "flase", "flias", "bottle", "plechovk", "pet flas"), "bottles-cans"),
    # Fittings.
    (("gulov kohut", "ball valve", "spatn klapk", "spatny ventil", "check valve", "klapkov ventil",
      "skrtiaci ventil", "motylov", "golyoscsap", "visszacsapo szelep"), "valves"),
    (("camlock",), "camlock"),
    (("tri clamp", "triclamp", "clamp$", "tri clover"), "tri-clamp"),
    (("duotight", "rychlospoj", "push in", "john guest", "kompresn spojk", "spojka rozdvojk",
      "spojka rohov", "spojka ucpavk", "pruchodk", "priechodk", "spojka prichytk"), "quick-connectors"),
    (("spona", "svorka", "oetiker", "izolacia$", "izolacn pask", "k flex", "pask", "prichytka hadice"),
     "clamps-tools"),
    (("hadica", "hadick", "hose", "tubing", "silikonova hadic", "tomlo$", "tomlok$"), "hoses"),
    (("trn$", "trn ", "redukcia", "redukce", "adapter", "nipel", "vsuvk", "koleno", "spojka",
      "matica", "fitting", "zavit", "bsp$", "zaslepk", "*idom", "konyok", "karmantyu", "kozcsavar",
      "forgoany", "menetes", "szukito", "hegesztheto", "npt$"), "threaded-fittings"),
    # Brewing.
    (("mlyn", "srotovni", "mill$", "grain mill"), "milling"),
    (("vystierk", "rmutov", "mash", "sladov kos", "kos na slad", "sito", "falosne dno", "false bottom",
      "scedz"), "mashing-lautering"),
    (("chladic", "chiller", "wort chill", "protiprudov", "doskov"), "wort-chilling"),
    (("cerpadl", "pump", "*szivatty"), "pumps"),
    (("brewzilla", "robobrew", "digiboil", "powerboil", "brewster", "wellbom", "varn kotol",
      "varny kotol", "kettle", "minipivovar", "mikropivovar"), "brewing-systems"),
    (("poklica", "whirlpool", "varecha", "hop tube", "destilac", "kladk",
      "vyhrevn", "topne teleso", "heating element", "hop spider", "hop sock", "sacok na chmel"),
     "brewing-accessories"),
    # Fermentation.
    (("fermzilla", "conicus", "kvasn nadob", "fermentor", "fermenter", "fermentacn nadob",
      "unitank", "kegmenter", "demizon", "kvasna kad"), "fermenters"),
    (("kvasn zatk", "fermentacn zatk", "kvasna zatka", "airlock", "bung", "hop bong", "dry hop",
      "prevzdusnov", "aeration", "miesadl", "plavak", "poistn ventil"), "fermenter-accessories"),
)

# Ingredient words, tried only for rows that are not equipment.
_INGREDIENT_NAME_RULES: Tuple[Tuple[Tuple[str, ...], str], ...] = (
    (("servomyces", "yeast nutri", "ziviny", "nutrient", "aromazyme", "enzym", "whirlfloc",
      "irish moss", "clarity", "chips", "dubov", "kavov zrn", "coffee", "pluch", "supky",
      "rice hull", "gypsum", "sadrovec", "campden"), "additives"),
    (("kvasink", "kvasnic", "kveik", "yeast", "*eleszto", "safale", "saflager", "safbrew", "lalbrew",
      "wildbrew", "lallemand", "fermentis", "brewmaster", "wyeast", "white labs", "mangrove"), "yeast"),
    (("laktoz", "lactose", "cukor", "cukr", "sugar", "dextroz", "glukoz", "med$", "extrakt", "extract",
      "koncentrat", "candi", "kandiz", "maltodextr"), "sugars-extracts"),
    (("pelet", "pellet", "chmel", "hop$", "hops$", "komlo"), "hops"),
    (("slad", "malt", "vlock", "flakes", "jacmen", "barley", "psenic", "ovsen", "raz"), "malts"),
    (("sol$", "soli$", "salt", "chlorid", "sulfat", "kyselina", "acid"), "water-treatment"),
)


def classify_name(name: Optional[str], *, ingredients: bool = True,
                  equipment: bool = True) -> Optional[str]:
    """The subcategory the product name points to, or None."""
    text = normalise(name)
    if not text:
        return None
    rule_sets: List[Tuple[Tuple[Tuple[str, ...], str], ...]] = []
    if equipment:
        rule_sets.append(_NAME_RULES)
    if ingredients:
        rule_sets.append(_INGREDIENT_NAME_RULES)
    for rules in rule_sets:
        for stems, sub in rules:
            if has_stem(text, stems):
                return sub
    return None


# ----------------------------------------------------------------------
# Classification
# ----------------------------------------------------------------------


@dataclass(frozen=True)
class Classification:
    category: str
    subcategory: str
    tags: Tuple[str, ...]
    # "path", "name", "coarse" or "none": what decided.
    source: str


def _part_of(thing: Optional[str], name: Optional[str]) -> Optional[str]:
    """A part of ``thing`` by its name (a Conicus jacket is a fermenter's
    accessory, not a fermenter), or None."""
    text = normalise(name or "")
    for stems, part in _PATH_PART_RULES.get(thing or "", ()):
        if has_stem(text, stems):
            return part
    return None


def classify(
    name: Optional[str],
    shop_category_path: Optional[str] = None,
    coarse_category: Optional[str] = None,
) -> Classification:
    """Our category, subcategory and tags for one supplier product."""
    coarse = (coarse_category or "").strip().lower() or None
    is_equipment = coarse in ("equipment",)
    is_ingredient = coarse in _INGREDIENT_COARSE
    sub: Optional[str] = None
    source = "none"

    # A specific ingredient section on a row the scraper called equipment
    # (a Hungarian shop's "Sörélesztők" yeasts): used when nothing else fits.
    path_fallback: Optional[str] = None

    path_rule = classify_path(shop_category_path)
    if path_rule is not None:
        path_sub, specific = path_rule
        if SUBCATEGORY_PARENT[path_sub] == "ingredients" and is_equipment:
            # A shop's "Doplnky" (accessories) under an equipment row.
            if specific:
                path_fallback = path_sub
            specific = False
            path_sub_ok = False
        else:
            path_sub_ok = True
        if specific:
            sub, source = path_sub, "path"
            if path_sub in _PATH_REFINEMENTS:
                named = _part_of(path_sub, name) or classify_name(name, ingredients=False)
                if named in _PATH_REFINEMENTS[path_sub]:
                    sub, source = named, "name"
        else:
            named = classify_name(name, ingredients=not is_equipment, equipment=not is_ingredient)
            named = _part_of(named, name) or named
            if named and _ACCESSORY_OF.get(named) == path_sub:
                # A FermZilla lid under "fermenter accessories" is not a fermenter.
                named = path_sub
            if named:
                sub, source = named, "name"
            elif path_sub_ok:
                sub, source = path_sub, "path"

    if sub is None:
        named = classify_name(name, ingredients=not is_equipment, equipment=not is_ingredient)
        named = _part_of(named, name) or named
        if named:
            sub, source = named, "name"
    if sub is None and path_fallback:
        sub, source = path_fallback, "path"
    if sub is None and coarse in _COARSE_FALLBACK:
        sub, source = _COARSE_FALLBACK[coarse], "coarse"
    if sub is None:
        sub, source = FALLBACK_SUBCATEGORY, "none"

    return Classification(
        category=SUBCATEGORY_PARENT[sub],
        subcategory=sub,
        tags=extract_tags(name, shop_category_path),
        source=source,
    )


# ----------------------------------------------------------------------
# Tags
# ----------------------------------------------------------------------

TAG_LABELS: Dict[str, str] = {
    "tri-clamp": "Tri-clamp",
    "tc-0.75": '0.75" tri-clamp',
    "tc-1.5": '1.5" tri-clamp',
    "tc-2": '2" tri-clamp',
    "tc-3": '3" tri-clamp',
    "tc-4": '4" tri-clamp',
    "camlock": "Camlock",
    "ball-lock": "Ball lock",
    "pin-lock": "Pin lock",
    "keg-a": "Flat (A-type) keg",
    "keg-s": "Bayonet (S-type) keg",
    "keg-m": "Kombi (M-type) keg",
    "keg-d": "Sankey (D-type) keg",
    "mini-keg": "Mini keg",
    "duotight": "Duotight",
    "mfl": '7/16" UNF (MFL)',
    "unf-1-1/8": '1-1/8" UNF',
    "inch-1/4": '1/4"',
    "inch-3/8": '3/8"',
    "inch-1/2": '1/2"',
    "inch-5/8": '5/8"',
    "inch-3/4": '3/4"',
    "inch-1": '1"',
    "w21.8": "W21.8 CO2 bottle",
    "g3/4": "G3/4 bottle",
    "w24.32": "W24.32 bottle",
    "tr21": "TR21 (SodaStream)",
    "m11x1": "M11x1 bulb",
    "line-4mm": "4 mm line",
    "line-5mm": "5 mm line",
    "line-6mm": "6 mm line",
    "line-6.35mm": "6.35 mm line",
    "line-8mm": "8 mm line",
    "line-9.5mm": "9.5 mm line",
    "line-10mm": "10 mm line",
    "line-12.7mm": "12.7 mm line",
    "line-13mm": "13 mm line",
    "line-16mm": "16 mm line",
    "line-19mm": "19 mm line",
    "line-25mm": "25 mm line",
    "cap-26mm": "26 mm caps",
    "cap-29mm": "29 mm caps",
    "co2": "CO2",
    "nitrogen": "Nitrogen",
    "pressure": "Pressure",
    "stainless": "Stainless steel",
    "silicone": "Silicone",
    "gas-side": "Gas side",
    "liquid-side": "Beer side",
    "fermzilla": "FermZilla",
    "brewzilla": "BrewZilla",
    "conicus": "Conicus",
    "brewster": "Brewster",
    "ferminator": "Ferminator",
    "nukatap": "Nukatap",
    "intertap": "Intertap",
    "lindr": "Lindr",
    "blowtie": "BlowTie",
    "rapt": "RAPT",
    "cannular": "Cannular",
    "itap": "BOEL iTap",
    "pygmy": "Pygmy",
    "oxebar": "Oxebar",
    "sodastream": "SodaStream",
    "kegland": "KegLand",
}

_TC_SIZES = (
    ("tc-0.75", (r"34\s*mm", r'0[.,]75\s*"')),
    ("tc-1.5", (r"50[.,]5\s*mm", r'1[.,]5\s*"', r"1\s+1/2\s*\"", r"(?<![\d.,])50\s*mm", r"(?<![\d.,])50[.,]5(?![\d])")),
    ("tc-2", (r"(?<![\d.,])64\s*mm", r'(?<![\d.,/-])2\s*"', r"(?<![\d.,])64(?![\d])")),
    ("tc-3", (r"(?<![\d.,])91\s*mm", r'(?<![\d.,/-])3\s*"')),
    ("tc-4", (r"(?<![\d.,])119\s*mm", r'(?<![\d.,/-])4\s*"', r"(?<![\d.,])119(?![\d])")),
)
_LINE_SIZES = {
    "4": "line-4mm", "5": "line-5mm", "6": "line-6mm", "6.35": "line-6.35mm", "6.4": "line-6.35mm",
    "8": "line-8mm", "9.5": "line-9.5mm", "10": "line-10mm", "12.7": "line-12.7mm",
    "13": "line-13mm", "16": "line-16mm", "19": "line-19mm", "25": "line-25mm",
}
_LINE_CONTEXT = (
    "hadic", "hadick", "hose", "line$", "tubing", "trn", "barb", "duotight", "spojk", "prichytk",
    "rychlospoj", "vyvodk", "sanitacn gulick", "narazac", "push in", "evabarrier", "eva barrier",
    "python", "izolac", "spona",
)
_KEG_CONTEXT = (
    "keg", "sud", "narazac", "narazec", "kyvet", "sanitacn", "party pip", "vycapn sad", "hradiac",
    "blowtie", "coupler", "ihla", "plnick", "spunding",
)
_INCH_FRACTION = re.compile(r'(?<![\d/.,-])(1/4|3/8|1/2|5/8|3/4)(?![\d/])')
_INCH_ONE = re.compile(r'(?<![\d/.,-])1\s*"')
_UNF_118 = re.compile(r"1[\s-]*1/8")
_MFL = re.compile(r"(?<![\d/])7/16|(?<![a-z])mfl(?![a-z])|(?<![\d/])716(?![\d])")
_MM = re.compile(r"(?<![\d.,x/-])(\d{1,2}(?:[.,]\d{1,2})?)\s*(?:x\s*\d+(?:[.,]\d+)?\s*)?mm(?![a-z])")
# "F5/8X12,7MM": the thread goes before the line size is read.
_THREAD_BEFORE_SIZE = re.compile(r"(?:[fm]\s?)?\d?/?\d+/\d+\s*\"?\s*x\s*")
_CAP = re.compile(r"(?<![\d.,])(26|29)\s*mm")


def _tag_text(text: Optional[str]) -> str:
    """Lower case, accents off, quotes and dashes plain; punctuation kept."""
    return " ".join(strip_accents(text or "").split())


def extract_tags(name: Optional[str], shop_category_path: Optional[str] = None) -> Tuple[str, ...]:
    """The tags of one product, sorted. From the name, plus the path for context."""
    raw = _tag_text(name)
    words = normalise(name)
    path_words = normalise(shop_category_path)
    context = f"{words} {path_words}"
    tags = set()

    if has_stem(words, ("tri clamp", "triclamp", "clamp$", "tri clover", "tc$")) and not has_stem(
            words, ("hose clamp", "hadicov", "spona")):
        tags.add("tri-clamp")
        for tag, patterns in _TC_SIZES:
            if any(re.search(p, raw) for p in patterns):
                tags.add(tag)
    if has_stem(words, ("camlock",)):
        tags.add("camlock")
    if has_stem(words, ("ball lock", "balllock", "ball lok")):
        tags.add("ball-lock")
    if has_stem(words, ("pin lock", "pinlock")) or re.search(r"\bpin\s*(/|a|and|&)\s*ball", raw):
        tags.add("pin-lock")
    if has_stem(context, _KEG_CONTEXT):
        if has_stem(words, ("plochy", "plochym", "a type$", "a typ$", "flat fitting")) or re.search(
                r"\ba[- ]type\b", raw):
            tags.add("keg-a")
        if has_stem(words, ("bajonet", "korb", "s type$", "s typ$", "bayonet")) or re.search(
                r"\bs[-/ ]?(type|d\))", raw):
            tags.add("keg-s")
        if has_stem(words, ("kombi", "m type$", "m typ$")) or re.search(r"\bm[- ]type\b", raw):
            tags.add("keg-m")
        if has_stem(words, ("sankey", "d type$")) or re.search(r"\bd[- ]type\b", raw):
            tags.add("keg-d")
    if has_stem(words, ("minikeg", "mini keg", "sudok", "sudky", "5l sud", "5 l sud")) or re.search(
            r"\b5\s*l\b.*\b(sud|keg|sudok)", raw):
        tags.add("mini-keg")
    if has_stem(words, ("duotight",)):
        tags.add("duotight")
    if _MFL.search(raw):
        tags.add("mfl")
    if _UNF_118.search(raw):
        tags.add("unf-1-1/8")
    stripped = _UNF_118.sub(" ", raw)
    if not has_stem(words, ("tri clamp", "triclamp", "clamp$")):
        for fraction in _INCH_FRACTION.findall(stripped):
            tags.add(f"inch-{fraction}")
        if _INCH_ONE.search(stripped):
            tags.add("inch-1")
    else:
        # A tri-clamp part with a thread: "Spojka CLAMP F1/2 64mm".
        for fraction in re.findall(r"[fm]\s?(1/4|3/8|1/2|3/4)", stripped):
            tags.add(f"inch-{fraction}")
    if re.search(r"w\s?21[.,]8", raw):
        tags.add("w21.8")
    if re.search(r"(?<![a-z])g\s?3/4", raw):
        tags.add("g3/4")
        tags.discard("inch-3/4")
    if re.search(r"w\s?24[.,]32", raw):
        tags.add("w24.32")
    if re.search(r"tr\s?21", raw) or has_stem(words, ("sodastream",)):
        tags.add("tr21")
    if re.search(r"m11\s?x\s?1(?![\d])", raw):
        tags.add("m11x1")
    if has_stem(context, _LINE_CONTEXT) and "tri-clamp" not in tags:
        for value in _MM.findall(_THREAD_BEFORE_SIZE.sub(" ", raw)):
            key = value.replace(",", ".")
            if key in _LINE_SIZES:
                tags.add(_LINE_SIZES[key])
    if has_stem(context, ("korunk", "crown cap", "zatkovac", "capper", "kupak", "zatk")):
        for size in _CAP.findall(raw):
            tags.add(f"cap-{size}mm")
    if has_stem(words, ("co2", "co 2", "bombick", "sodastream", "oxid uhlicit", "carbonat", "karboniz")):
        tags.add("co2")
    if has_stem(words, ("n2$", "dusik", "nitrogen", "nitro", "beer gas")):
        tags.add("nitrogen")
    if has_stem(words, ("tlak", "pressure", "nyomas", "psi$", "prv$", "poistn ventil", "spund",
                        "hradiac", "protitlak", "bar$")) or re.search(r"\d\s*bar\b", raw):
        tags.add("pressure")
    if has_stem(words, ("nerez", "stainless", "rozsdamentes", "inox", "rvs$", "ss$", "nerezov")):
        tags.add("stainless")
    if has_stem(words, ("silikon", "silicone", "szilikon")):
        tags.add("silicone")
    if has_stem(context, ("narazac", "narazec", "uzaver kyvet", "uzavery kyvet", "ihla", "disconnect",
                          "spojka ball lock", "ball lock")):
        if has_stem(words, ("plyn", "gas$", "gaz$")):
            tags.add("gas-side")
        if has_stem(words, ("napoj", "liquid", "beverage", "beer out")):
            tags.add("liquid-side")
    families = (
        ("fermzilla", ("fermzill", "all rounder")),
        ("brewzilla", ("brewzill", "robobrew")),
        ("conicus", ("conicus",)),
        ("brewster", ("brewster",)),
        ("ferminator", ("ferminator", "fercubator")),
        ("nukatap", ("nukatap",)),
        ("intertap", ("intertap",)),
        ("lindr", ("lindr", "koh lindr")),
        ("blowtie", ("blowtie",)),
        ("rapt", ("rapt$",)),
        ("cannular", ("cannular",)),
        ("itap", ("itap$",)),
        ("pygmy", ("pygmy",)),
        ("oxebar", ("oxebar", "pco38")),
        ("sodastream", ("sodastream",)),
        ("kegland", ("kegland",)),
    )
    for tag, stems in families:
        if has_stem(words, stems) or (tag == "kegland" and re.search(r"\bkl\d{4,}", raw)):
            tags.add(tag)
    return tuple(sorted(tags))


# ----------------------------------------------------------------------
# Helpers for the service and the API
# ----------------------------------------------------------------------


def tree_with_counts(
    sub_counts: Dict[str, int],
    tag_counts: Optional[Dict[str, int]] = None,
) -> Dict[str, object]:
    """The tree as plain data with product counts; empty subcategories kept
    out so the filter only offers what there is."""
    categories = []
    for category in TREE:
        subs = [
            {"key": s.key, "label": s.label, "count": int(sub_counts.get(s.key, 0))}
            for s in category.subcategories
            if sub_counts.get(s.key, 0)
        ]
        if not subs:
            continue
        categories.append({
            "key": category.key,
            "label": category.label,
            "count": sum(s["count"] for s in subs),
            "subcategories": subs,
        })
    tags = [
        {"key": key, "label": TAG_LABELS.get(key, key), "count": int(count)}
        for key, count in sorted((tag_counts or {}).items(), key=lambda kv: (-kv[1], kv[0]))
        if count
    ]
    return {"version": CLASSIFIER_VERSION, "categories": categories, "tags": tags}


def subcategories_of(category: str) -> Sequence[str]:
    for item in TREE:
        if item.key == category:
            return [s.key for s in item.subcategories]
    return []


def is_known_category(key: Optional[str]) -> bool:
    return bool(key) and key in CATEGORY_LABELS


def is_known_subcategory(key: Optional[str]) -> bool:
    return bool(key) and key in SUBCATEGORY_LABELS
