"""Shared pieces of the whole-catalogue scrapers (#690).

A catalogue scraper walks one shop's entire catalogue through a
``PoliteFetcher`` and yields one plain dict per product (``CatalogueItem``
below names the keys). It prefers structured data -- a JSON API, the sitemap,
schema.org JSON-LD -- over parsing HTML.

The helpers here are pure: sitemap and JSON-LD parsing, package sizes,
prices, the HoppyBrew category a shop category maps to, short descriptions.
None of them touches the network or the database.
"""

from __future__ import annotations

import html as html_lib
import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Iterable, Iterator, List, Optional, Tuple
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from defusedxml import ElementTree as SafeET

from Services.Scrapers.polite_fetcher import PoliteFetcher

# The keys of a scraped product. Only name and url are required.
#   name, url, external_id, sku, category (HoppyBrew: fermentable, hop,
#   yeast, misc, equipment, other), category_path ("A > B > C", the shop's),
#   price (Decimal, incl. VAT as shown), currency, package_size ("100g"),
#   package_unit ("g"), package_size_value (Decimal, in g / ml / pcs),
#   in_stock (bool or None when the shop does not say), availability (text),
#   image_url, description, manufacturer, extra (dict, kept in product_data)
CatalogueItem = Dict[str, Any]

HOPPYBREW_CATEGORIES = ("fermentable", "hop", "yeast", "misc", "equipment", "other")


class CatalogueScraper:
    """Base class: subclasses implement ``iter_products``.

    ``complete`` is set by the subclass once the whole catalogue has been
    listed without a listing page failing. Only a complete run may mark the
    products it did not see as gone (``supplier_catalogue_service``).
    ``page_size`` turns the API's ``max_pages`` into an item cap for a quick
    scrape: ``max_pages * page_size`` products.

    ``unavailable`` is set, with the reason in words, when the shop is not
    selling right now -- a maintenance page, or a catalogue that lists no
    products at all. The run then ends as ``unavailable`` rather than
    ``failed``, its log says why, and nothing is marked gone.
    """

    scraper_type = ""
    display_name = ""
    default_base_url = ""
    default_delay_seconds = 2
    page_size = 50

    def __init__(self, fetcher: PoliteFetcher, base_url: Optional[str] = None):
        self.fetcher = fetcher
        self.base_url = (base_url or self.default_base_url).rstrip("/")
        self.complete = False
        self.errors: List[dict] = []
        # URLs whose fetch failed for a reason other than "not found": their
        # products are not marked gone on the strength of this run.
        self.unsure_urls: set = set()
        self.notes: List[str] = []
        self.unavailable: Optional[str] = None

    def iter_products(self) -> Iterator[CatalogueItem]:  # pragma: no cover
        raise NotImplementedError

    def record_error(self, url: str, error: Exception) -> None:
        status = getattr(error, "status", None)
        self.errors.append({"url": url, "error": str(getattr(error, "reason", error))})
        if status != 404 and status != 410:
            self.unsure_urls.add(url)


# ----------------------------------------------------------------------
# Sitemaps
# ----------------------------------------------------------------------

def parse_sitemap(xml_text: str) -> Dict[str, List[Dict[str, Any]]]:
    """``{"sitemaps": [...], "urls": [...]}`` from a sitemap or sitemap index.

    Each url entry: ``loc``, ``lastmod``, ``priority`` (float or None),
    ``images`` (list of URLs) and ``image_titles``. Elements are matched by
    local name, whatever their namespace (one shop's sitemap declares
    Google's old one). Parsed with defusedxml: the XML comes from the shop.
    """
    root = SafeET.fromstring(xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text)
    result: Dict[str, List[Dict[str, Any]]] = {"sitemaps": [], "urls": []}
    if _local(root.tag) == "sitemapindex":
        for node in _children(root, "sitemap"):
            loc = _child_text(node, "loc")
            if loc:
                result["sitemaps"].append({"loc": loc, "lastmod": _child_text(node, "lastmod")})
        return result
    for node in _children(root, "url"):
        loc = _child_text(node, "loc")
        if not loc:
            continue
        priority = _child_text(node, "priority")
        try:
            priority_value = float(priority) if priority else None
        except ValueError:
            priority_value = None
        images = []
        titles = []
        for image in _children(node, "image"):
            image_loc = _child_text(image, "loc")
            if image_loc:
                images.append(image_loc)
            title = _child_text(image, "title")
            if title:
                titles.append(title)
        result["urls"].append({
            "loc": loc,
            "lastmod": _child_text(node, "lastmod"),
            "priority": priority_value,
            "images": images,
            "image_titles": titles,
        })
    return result


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _children(node, name: str):
    return [child for child in list(node) if _local(child.tag) == name]


def _child_text(node, name: str) -> Optional[str]:
    for child in _children(node, name):
        if child.text and child.text.strip():
            return child.text.strip()
    return None


# ----------------------------------------------------------------------
# JSON-LD
# ----------------------------------------------------------------------

_LD_RE = re.compile(
    r"<script[^>]*type=[\"']application/ld\+json[\"'][^>]*>(.*?)</script>",
    re.IGNORECASE | re.DOTALL,
)


def extract_json_ld(html: str) -> List[Dict[str, Any]]:
    """Every JSON-LD object on the page, ``@graph`` entries flattened."""
    blocks: List[Dict[str, Any]] = []
    for match in _LD_RE.finditer(html or ""):
        raw = match.group(1).strip()
        try:
            data = json.loads(raw)
        except ValueError:
            # Some shops leave raw newlines inside strings.
            try:
                data = json.loads(re.sub(r"[\r\n\t]+", " ", raw))
            except ValueError:
                continue
        for obj in data if isinstance(data, list) else [data]:
            if not isinstance(obj, dict):
                continue
            if isinstance(obj.get("@graph"), list):
                blocks.extend(o for o in obj["@graph"] if isinstance(o, dict))
            else:
                blocks.append(obj)
    return blocks


def _types(obj: Dict[str, Any]) -> List[str]:
    value = obj.get("@type")
    if isinstance(value, list):
        return [str(v) for v in value]
    return [str(value)] if value else []


def find_ld(blocks: Iterable[Dict[str, Any]], type_name: str) -> Optional[Dict[str, Any]]:
    for obj in blocks:
        if type_name in _types(obj):
            return obj
    return None


def breadcrumb_names(blocks: Iterable[Dict[str, Any]], skip_home: bool = True) -> List[str]:
    """The names of a BreadcrumbList, in order, without the home link."""
    crumbs = find_ld(blocks, "BreadcrumbList")
    if not crumbs:
        return []
    items = crumbs.get("itemListElement") or []
    ordered = sorted(
        (i for i in items if isinstance(i, dict)),
        key=lambda i: _to_int(i.get("position"), 0),
    )
    names = []
    for item in ordered:
        name = item.get("name")
        if not name and isinstance(item.get("item"), dict):
            name = item["item"].get("name")
        if name:
            names.append(clean_inline(str(name)))
    if skip_home and names and ordered:
        first_url = ordered[0].get("item")
        if isinstance(first_url, dict):
            first_url = first_url.get("@id")
        if isinstance(first_url, str) and urlparse(first_url).path in ("", "/"):
            names = names[1:]
    return names


def ld_offer(product: Dict[str, Any]) -> Dict[str, Any]:
    offers = product.get("offers")
    if isinstance(offers, list):
        offers = offers[0] if offers else {}
    if isinstance(offers, dict) and "AggregateOffer" in _types(offers):
        inner = offers.get("offers")
        if isinstance(inner, list) and inner:
            return {**offers, **inner[0]}
    return offers if isinstance(offers, dict) else {}


def ld_image(product: Dict[str, Any]) -> Optional[str]:
    image = product.get("image")
    if isinstance(image, list):
        image = image[0] if image else None
    if isinstance(image, dict):
        image = image.get("url") or image.get("contentUrl")
    return str(image) if image else None


def ld_availability(offer: Dict[str, Any]) -> Tuple[Optional[bool], Optional[str]]:
    value = offer.get("availability")
    if not value:
        return None, None
    name = str(value).rsplit("/", 1)[-1]
    in_stock = name in ("InStock", "LimitedAvailability", "OnlineOnly", "InStoreOnly")
    if name in ("PreOrder", "BackOrder", "PreSale"):
        in_stock = False
    return in_stock, name


def ld_brand(product: Dict[str, Any]) -> Optional[str]:
    for key in ("brand", "manufacturer"):
        value = product.get(key)
        if isinstance(value, dict):
            value = value.get("name")
        if isinstance(value, list) and value:
            value = value[0].get("name") if isinstance(value[0], dict) else value[0]
        if value:
            return clean_inline(str(value))
    return None


# ----------------------------------------------------------------------
# Text, prices, package sizes
# ----------------------------------------------------------------------


def clean_inline(text: str) -> str:
    return re.sub(r"\s+", " ", html_lib.unescape(text or "")).strip()


# Words of a "the shop is down" page, in the shops' languages.
_MAINTENANCE_WORDS = (
    "nedostupn",            # sk/cz: (momentálne) nedostupná
    "technických príčin",   # sk: z technických príčin
    "technických důvodů",   # cz
    "údržb",                # sk/cz: údržba
    "karbantart",           # hu: karbantartás
    "maintenance",
    "temporarily unavailable",
    "wartungsarbeiten",
)
# A maintenance page is short; a shop's real home page has far more text,
# so a footer that happens to say "maintenance" is not mistaken for one.
_MAINTENANCE_MAX_TEXT = 1500


def maintenance_notice(html: Optional[str]) -> Optional[str]:
    """The notice of a "shop temporarily down" page, or None.

    A page counts when its visible text is short and says the site is
    unavailable or under maintenance -- as one shop's home page did on
    12 and 13 Dec 2026. Returns the sentence that says so ("Z technických
    príčin je stránka momentálne nedostupná."), at most 300 characters.
    """
    if not html:
        return None
    soup = BeautifulSoup(html, "html.parser")
    for node in soup(["script", "style", "template", "noscript"]):
        node.decompose()
    body = soup.body or soup
    text = clean_inline(body.get_text(" "))
    if not text or len(text) > _MAINTENANCE_MAX_TEXT:
        return None
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        lowered = sentence.lower()
        if any(word in lowered for word in _MAINTENANCE_WORDS):
            if len(sentence) > 300:
                sentence = sentence[:297].rsplit(" ", 1)[0] + "..."
            return sentence
    return None


def html_to_text(fragment: Optional[str], limit: int = 1000) -> Optional[str]:
    """Plain text of an HTML fragment, cut at ``limit`` characters on a word."""
    if not fragment:
        return None
    text = BeautifulSoup(fragment, "html.parser").get_text(" ")
    text = clean_inline(text)
    if not text:
        return None
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip(" ,.;:") + "..."
    return text


def to_price(value: Any) -> Optional[Decimal]:
    """A price as a Decimal with two places, from 12.5, "12,50", "1 340"."""
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, (int, float)):
        number = Decimal(str(value))
    else:
        text = re.sub(r"[^\d,.\-]", "", str(value))
        if not text:
            return None
        if "," in text and "." in text:
            # The later one is the decimal mark.
            if text.rfind(",") > text.rfind("."):
                text = text.replace(".", "").replace(",", ".")
            else:
                text = text.replace(",", "")
        elif "," in text:
            text = text.replace(",", ".")
        try:
            number = Decimal(text)
        except InvalidOperation:
            return None
    if number < 0:
        return None
    return number.quantize(Decimal("0.01"))


_UNIT_FACTORS = {
    "kg": ("g", Decimal(1000)),
    "g": ("g", Decimal(1)),
    "mg": ("g", Decimal("0.001")),
    "l": ("ml", Decimal(1000)),
    "ml": ("ml", Decimal(1)),
    "cl": ("ml", Decimal(10)),
    "dl": ("ml", Decimal(100)),
    "pcs": ("pcs", Decimal(1)),
}
_UNIT_ALIASES = {
    "kg": "kg", "kilo": "kg", "kilogram": "kg",
    "g": "g", "gr": "g", "gram": "g", "grams": "g",
    "mg": "mg",
    "l": "l", "liter": "l", "litre": "l", "liters": "l", "litres": "l", "lit": "l",
    "ml": "ml", "cl": "cl", "dl": "dl",
    "ks": "pcs", "db": "pcs", "pcs": "pcs", "pc": "pcs", "st": "pcs", "stuks": "pcs",
}
_PACKAGE_RE = re.compile(
    r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*"
    r"(kg|kilogram|kilo|grams|gram|gr|g|mg|liters|litres|liter|litre|lit|l|ml|cl|dl|ks|db|pcs|pc|stuks|st)"
    r"(?![\w])",
    re.IGNORECASE,
)


def parse_package(*texts: Optional[str]) -> Tuple[Optional[str], Optional[str], Optional[Decimal]]:
    """``("100g", "g", 100)`` from the first text naming a size.

    The value is in the base unit (g, ml or pcs), as the other scrapers store
    it: a 1 kg bag is ``("1kg", "kg", 1000)``. "5 ks" (pieces) counts pieces.
    """
    for text in texts:
        if not text:
            continue
        for match in _PACKAGE_RE.finditer(str(text)):
            raw_number = match.group(1).replace(",", ".")
            unit = _UNIT_ALIASES.get(match.group(2).lower())
            if not unit:
                continue
            try:
                number = Decimal(raw_number)
            except InvalidOperation:
                continue
            if number <= 0:
                continue
            base, factor = _UNIT_FACTORS[unit]
            value = (number * factor).quantize(Decimal("0.001"))
            if value >= Decimal("10000000"):  # NUMERIC(10, 3)
                continue
            shown = _format_number(number)
            return f"{shown}{unit}", unit, value
    return None, None, None


def _format_number(number: Decimal) -> str:
    text = format(number.normalize(), "f")
    return text


def price_per_unit(price: Optional[Decimal], size_value: Optional[Decimal]) -> Optional[Decimal]:
    if price is None or not size_value:
        return None
    return (price / size_value).quantize(Decimal("0.00000001"))


def _to_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


# ----------------------------------------------------------------------
# Categories
# ----------------------------------------------------------------------

# Word starts per HoppyBrew category, in the shops' languages (sk, hu, en,
# nl, de). A word matches at the start of a word only ("doplnky" is not
# "pln...", "double" is not "dub..."). The category path decides when it
# can; equipment words in the path win over ingredient ones, unless the path
# is plainly an ingredient section.
_EQUIPMENT_WORDS = (
    "mlyn", "šrot", "darál", "malm", "malom", "roppant", "mill", "molen", "kotl", "kotol", "kettle", "ketel",
    "fermentor", "fermenter", "kvasné nádob", "kvasných nádob", "kvasná nádob",
    "erjesztő", "vessel", "tank", "keg", "sud", "hordó", "pump", "čerpad",
    "szivatty", "teplomer", "hőmér", "thermomet", "hydromet", "cukromer",
    "refrakto", "meran", "meria", "mérés", "mérő", "measur", "filter", "filtr",
    "szűr", "plnič", "plnen", "töltő", "kohút", "csap", "tap", "hadic", "tömlő",
    "tube", "tubing", "hose", "valve", "ventil", "szelep", "clean", "sanit",
    "tisztít", "bottle", "fľaš", "flaš", "palack", "fles", "crown", "vrchnák",
    "korunk", "kupak", "cork", "kurk", "dugó", "zátk", "chill", "chlad", "hűt",
    "cool", "regulát", "regulat", "redukčn", "bombič", "camlock", "clamp",
    "narážač", "spoj", "fitting", "coupler", "csatlakoz", "equipment",
    "zariaden", "eszköz", "accessor", "príslušenst", "kiegészít", "brush",
    "kef", "minipivovar", "mikropivovar", "dispens", "výčap", "lid", "bung",
    "graduated", "jug", "flask", "press", "lis na", "scale", "váh", "mérleg",
    "book", "kniha", "könyv", "magazine", "gift", "voucher", "poukaz", "glass",
    "pohár", "box", "spare", "náhradn", "alkatrész", "heating", "ohrev",
    "fűt", "stirr", "miešad", "keverő", "siphon", "sifón", "airlock",
)
_INGREDIENT_SECTION = (
    "slad", "malt", "maláta", "mout", "komló", "chmeľ", "chmel", "hop", "yeast",
    "élesztő", "kvasink", "kvasnic", "suroviny", "alapanyag", "ingredient",
)
_KEYWORDS = (
    ("yeast", ("kvasink", "kvasnic", "élesztő", "eleszto", "yeast", "gist", "hefe",
               "bacteri", "baktér", "kultúr", "culture", "fermentis", "lallemand",
               "lalbrew", "wyeast", "white labs", "safale", "saflager", "safbrew",
               "safspirit", "wildbrew", "mangrove jack's m", "m44", "us-05")),
    ("hop", ("chmeľ", "chmel", "komló", "komlo", "hop", "hopfen", "houblon")),
    ("fermentable", ("slad", "malát", "malata", "malt", "mout", "extrakt", "mladin",
                     "koncentrát", "concentrate", "wort",
                     "extract", "kivonat", "cukor", "cukr", "sugar", "suiker",
                     "zucker", "dextróz", "dextros", "glukóz", "glucose", "honey",
                     "méz", "vločk", "pehely", "zabpehely", "flakes", "vlokken",
                     "obilnin", "gabona", "grain", "laktóz", "lactose", "candi",
                     "kandiz", "ryž", "rice", "rizs", "zab", "oat", "haver")),
    ("misc", ("prísad", "doplnk", "adalék", "additive", "toevoeg", "clarif",
              "číren", "derít", "acid", "kyselin", "sav", "zuur", "enzym", "salt",
              "soľ", "sók", "minerál", "mineral", "chips", "forgács", "dubov", "oak",
              "tölgy", "eiken", "aróm", "aroma", "fűszer", "spice", "herb", "kruid",
              "bylin", "koren", "nutri", "živin", "tápanyag", "irish moss",
              "whirlfloc", "campden", "káv", "coffee", "kávé", "stabiliz",
              "conserv", "konzerv", "tannin", "tanín", "gypsum", "sádr")),
)


def _has_word(text: str, words) -> bool:
    return any(re.search(r"(?<!\w)" + re.escape(word), text) for word in words)


def _segment_category(text: str, *, is_name: bool) -> Optional[str]:
    lowered = text.lower()
    if _has_word(lowered, _EQUIPMENT_WORDS):
        return "equipment"
    for category, words in _KEYWORDS:
        if _has_word(lowered, words):
            return category
    if _has_word(lowered, _EQUIPMENT_WORDS):
        return "equipment"
    return None


def map_category(*texts: Optional[str]) -> str:
    """The HoppyBrew category for a shop category path and product name.

    The category path (the first text) decides when it can, from its deepest
    section up: "Brewing > Microbreweries and concentrates > Wort
    concentrates" is a fermentable, though its middle section names
    equipment. The name only breaks a tie. Anything unrecognised is "other".
    """
    for index, text in enumerate(texts):
        if not text:
            continue
        sections = [str(text)]
        if index == 0:
            sections = [part for part in reversed(str(text).split(">")) if part.strip()]
        for section in sections:
            category = _segment_category(section, is_name=index > 0)
            if category:
                return category
    return "other"


def first_text(*values: Any) -> Optional[str]:
    for value in values:
        if value:
            text = clean_inline(str(value))
            if text:
                return text
    return None


# ----------------------------------------------------------------------
# Fetch helpers
# ----------------------------------------------------------------------

# A sitemap larger than this, unpacked, is refused (a .gz could be a bomb).
MAX_SITEMAP_BYTES = 50 * 1024 * 1024


def fetch_sitemap(fetcher: PoliteFetcher, url: str) -> Dict[str, List[Dict[str, Any]]]:
    """Fetch and parse one sitemap, unpacking a gzipped one (``.xml.gz``)."""

    import zlib

    response = fetcher.get(url, accept="application/xml,text/xml,*/*")
    content = getattr(response, "content", b"") or b""
    if content[:2] == b"\x1f\x8b":
        decompressor = zlib.decompressobj(16 + zlib.MAX_WBITS)
        content = decompressor.decompress(content, MAX_SITEMAP_BYTES + 1)
        if len(content) > MAX_SITEMAP_BYTES:
            raise ValueError(f"Sitemap too large unpacked: {url}")

    elif len(content) > MAX_SITEMAP_BYTES:
        raise ValueError(f"Sitemap too large: {url}")
    fetcher.stats.bytes += len(content)
    return parse_sitemap(content.decode("utf-8", errors="replace"))


def meta_content(html: str, *names: str) -> Optional[str]:
    """The first ``<meta property|name=... content=...>`` among ``names``."""
    soup = BeautifulSoup(html or "", "html.parser")
    for name in names:
        tag = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
        if tag and tag.get("content"):
            return clean_inline(str(tag.get("content")))
    return None


def parse_product_page(html: str, url: str, *, currency: str = "EUR") -> Optional[CatalogueItem]:
    """A product page's schema.org Product (JSON-LD), as a catalogue item.

    Falls back to the Open Graph tags (og:title, og:image,
    product:price:amount) when the page has no Product block but says it is a
    product (``og:type`` product). None for any other page.
    """
    blocks = extract_json_ld(html)
    product = find_ld(blocks, "Product")
    crumbs = breadcrumb_names(blocks)
    if product is None:
        # Shoptet and PrestaShop themes say it in microdata instead.
        product = microdata_product(html)
        if product is not None and not crumbs:
            crumbs = product.pop("_breadcrumbs", [])
            if crumbs and crumbs[0].lower() in ("úvod", "úvodní stránka", "domů", "domov", "home", "főoldal"):
                crumbs = crumbs[1:]
    og_type = (meta_content(html, "og:type") or "").lower()

    if product is None and "product" not in og_type:
        return None

    product = product or {}
    offer = ld_offer(product)
    name = first_text(product.get("name"), meta_content(html, "og:title"))
    if not name:
        return None
    page_url = product.get("url") if isinstance(product.get("url"), str) else None
    price = to_price(offer.get("price") if offer else None)
    if price is None:
        price = to_price(offer.get("lowPrice") if offer else None)
    if price is None:
        price = to_price(meta_content(html, "product:price:amount", "og:price:amount"))
    item_currency = first_text(
        offer.get("priceCurrency") if offer else None,
        meta_content(html, "product:price:currency", "og:price:currency"),
        currency,
    )
    in_stock, availability = ld_availability(offer) if offer else (None, None)
    if in_stock is None:
        stock_meta = (meta_content(html, "product:availability", "og:availability") or "").lower()
        if stock_meta:
            in_stock = stock_meta in ("instock", "in stock", "in_stock", "available")
            availability = stock_meta

    # The offer's category ("Alapanyagok > Komlók") or the breadcrumbs, the
    # last crumb dropped when it is the product itself.
    path_parts: List[str] = []
    offer_category = (offer.get("category") if offer else None) or product.get("category")
    if isinstance(offer_category, str) and offer_category.strip():
        # "A > B > C"; only a path without ">" is split on "/" or "|", so a
        # name like "Manometr 50mm/0-300bar" in the last crumb stays whole.
        separator = r"\s*>\s*" if ">" in offer_category else r"\s*[/|]\s*"
        path_parts = [clean_inline(p) for p in re.split(separator, offer_category) if p.strip()]
        if path_parts and path_parts[0].lower() in ("úvod", "úvodní stránka", "domů", "domov", "home", "főoldal"):
            path_parts = path_parts[1:]
        if path_parts and path_parts[-1] == name:
            path_parts = path_parts[:-1]
    elif crumbs:
        path_parts = crumbs[:-1] if crumbs[-1] == name else crumbs
    path = " > ".join(path_parts)

    sku = first_text(product.get("sku"), product.get("productID"), product.get("mpn"))
    own = html_to_text(product.get("description"), limit=600)
    if own and len(own) <= 400:
        description = own
    else:
        description = first_text(meta_content(html, "og:description", "description")) or own
    if description and len(description) > 1000:
        description = html_to_text(description)
    package_size, package_unit, package_value = parse_package(name)

    extra: Dict[str, Any] = {}
    for prop in product.get("additionalProperty") or []:
        if isinstance(prop, dict) and prop.get("name") and prop.get("value") not in (None, ""):
            extra.setdefault("properties", {})[clean_inline(str(prop["name"]))] = clean_inline(str(prop["value"]))
    gtin = first_text(product.get("gtin13"), product.get("gtin"), product.get("gtin8"))
    if gtin:
        extra["gtin"] = gtin

    return {
        "name": name,
        "url": page_url or url,
        "external_id": sku,
        "sku": sku,
        "category": map_category(path, name),
        "category_path": path,
        "price": price,
        "currency": (item_currency or currency).upper()[:3],
        "package_size": package_size,
        "package_unit": package_unit,
        "package_size_value": package_value,
        "in_stock": in_stock,
        "availability": availability,
        "image_url": ld_image(product) or meta_content(html, "og:image"),
        "description": description,
        "manufacturer": ld_brand(product),
        "extra": extra,
    }


_PRICE_IN_TEXT = re.compile(
    r"(\d{1,3}(?:[ \u00a0.]\d{3})*(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)\s*(?:€|EUR|Ft|HUF)",
    re.IGNORECASE,
)


def price_in_text(text: Optional[str]) -> Optional[Decimal]:
    """The first price written with a currency sign ("12,50 €", "1 340 Ft")."""
    if not text:
        return None
    match = _PRICE_IN_TEXT.search(text)
    if not match:
        return None
    raw = match.group(1).replace(" ", " ")
    # "1 340" and "1.340,50": thousands separators out first.
    if re.search(r"[ .]\d{3}(?:[.,]|$)", raw) and not re.search(r"\.\d{1,2}$", raw):
        raw = raw.replace(" ", "").replace(".", "")
    return to_price(raw.replace(" ", ""))


def parse_basic_product_page(html: str, url: str, *, currency: str = "EUR") -> Optional[CatalogueItem]:
    """A product page without structured data: <h1>, a price, a picture.

    The last resort after ``parse_product_page``. A page is taken for a
    product only if it has both a heading and a price.
    """
    soup = BeautifulSoup(html or "", "html.parser")
    heading = soup.find("h1")
    name = clean_inline(heading.get_text(" ")) if heading else None
    if not name:
        return None
    price_node = soup.find(attrs={"itemprop": "price"})
    price = None
    if price_node is not None:
        price = to_price(price_node.get("content") or price_node.get_text(" "))
    if price is None:
        for node in soup.select("[class*=price], [id*=price]"):
            price = price_in_text(node.get_text(" "))
            if price is not None:
                break
    if price is None:
        return None
    image = meta_content(html, "og:image")
    description = meta_content(html, "og:description", "description")
    package_size, package_unit, package_value = parse_package(name)
    return {
        "name": name,
        "url": url,
        "external_id": None,
        "sku": None,
        "category": map_category(None, name),
        "category_path": "",
        "price": price,
        "currency": currency,
        "package_size": package_size,
        "package_unit": package_unit,
        "package_size_value": package_value,
        "in_stock": None,
        "availability": None,
        "image_url": image,
        "description": description,
        "manufacturer": None,
        "extra": {},
    }


# ----------------------------------------------------------------------
# Microdata (itemscope / itemprop), for shops without JSON-LD
# ----------------------------------------------------------------------


def _is_type(node, type_name: str) -> bool:
    itemtype = node.get("itemtype") or ""
    return any(t.rstrip("/").endswith("/" + type_name) for t in itemtype.split())


def _owner_scope(node):
    for parent in node.parents:
        if parent.has_attr("itemscope"):
            return parent
    return None


def _prop_value(node) -> Optional[str]:
    if node.has_attr("itemscope"):
        return None
    for attr in ("content",):
        if node.get(attr):
            return str(node.get(attr))
    if node.name in ("link", "a") and node.get("href"):
        return str(node.get("href"))
    if node.name == "img":
        return str(node.get("data-src") or node.get("src") or "") or None
    if node.name == "meta":
        return None
    text = clean_inline(node.get_text(" "))
    return text or None


def microdata_props(scope) -> Dict[str, list]:
    """The itemprops that belong to ``scope`` itself (not to nested items).

    A nested item (an Offer, a Brand) is returned as its element.
    """
    props: Dict[str, list] = {}
    for node in scope.find_all(attrs={"itemprop": True}):
        if _owner_scope(node) is not scope:
            continue
        for name in str(node.get("itemprop")).split():
            props.setdefault(name, []).append(node if node.has_attr("itemscope") else _prop_value(node))
    return props


def _first(props: Dict[str, list], name: str):
    for value in props.get(name) or []:
        if value:
            return value
    return None


def microdata_product(html: str) -> Optional[Dict[str, Any]]:
    """The page's schema.org Product in microdata, as a JSON-LD-like dict.

    Products nested in it ("isSimilarTo", related products) are ignored, and
    so are reviews: nothing about the reviewers is read.
    """
    soup = BeautifulSoup(html or "", "html.parser")
    product = None
    for node in soup.find_all(attrs={"itemscope": True}):
        if _is_type(node, "Product") and not any(
            p.has_attr("itemscope") and _is_type(p, "Product") for p in node.parents
        ):
            product = node
            break
    if product is None:
        return None
    props = microdata_props(product)
    result: Dict[str, Any] = {"@type": "Product"}
    for key in ("name", "sku", "productID", "mpn", "gtin13", "description", "category", "url"):
        value = _first(props, key)
        if isinstance(value, str):
            result[key] = value
    image = _first(props, "image")
    if isinstance(image, str):
        result["image"] = image
    for key in ("brand", "manufacturer"):
        value = _first(props, key)
        if value is not None and not isinstance(value, str):
            value = _first(microdata_props(value), "name")
        if value:
            result[key] = value
    offer_node = _first(props, "offers")
    if offer_node is not None and not isinstance(offer_node, str):
        offer_props = microdata_props(offer_node)
        offer: Dict[str, Any] = {"@type": "Offer"}
        for key in ("price", "lowPrice", "priceCurrency", "availability"):
            value = _first(offer_props, key)
            if isinstance(value, str):
                offer[key] = value
        result["offers"] = offer
    crumbs = []
    for node in soup.find_all(attrs={"itemscope": True}):
        if _is_type(node, "BreadcrumbList"):
            for item in node.find_all(attrs={"itemscope": True}):
                if _is_type(item, "ListItem"):
                    name = _first(microdata_props(item), "name")
                    if isinstance(name, str):
                        crumbs.append(name)
            break
    if crumbs:
        result["_breadcrumbs"] = crumbs
    return result
