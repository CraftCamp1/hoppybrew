"""The Shared Recipes page: a public collection of recipes, read over the web.

The collection is a folder of files on a static web server (by default the
GitHub Pages site of the project's recipes repository)::

    <address>index.json              a summary of every recipe
    <address>recipes/<slug>.json     one recipe (modules/shared_recipe_format.py)
    <address>ratings/<slug>.json     its ratings, once somebody has rated it
    <address>shops.json              shops by country (modules/shop_directory.py)

This module fetches those, keeps them for a while, lists and searches them,
copies one into this install and turns one of this install's recipes into a
file its owner can submit. The router is ``api/endpoints/shared_recipes.py``;
the functions here take plain arguments (and a ``Session`` where they need
one) and import nothing from FastAPI, so other backend code can call them.

**When the network is used.** Only inside :func:`load_index` and
:func:`get_recipe`, which run when somebody opens the page or a recipe on it,
or a view of the Styles page that marks shared recipes (the chart, "Find by
taste").
Nothing is fetched at startup, on a schedule or for a health check, and with
the address set to nothing (``HOPPYBREW_SHARED_RECIPES_URL=``) nothing is
fetched at all.

**What the other side learns.** That an address asked for a file. The request
carries a fixed ``User-Agent`` that says neither which version nor whose
install this is, and no cookie, token or referrer.

**What is trusted.** Nothing that comes back:

* the address must be https, and every URL is built here from that address and
  a slug this module has checked: a ``path`` or link inside the index is never
  followed;
* the request goes through ``utils.safe_fetch`` (public addresses only, the
  connection pinned to the address that was checked, no proxy) with
  ``max_redirects=0``: a redirect is refused, to another host or to the same;
* there is a connect, a read and an overall time limit, and a size limit that
  counts the bytes as they arrive;
* what arrives is validated field by field. A bad entry in the index is left
  out and logged; a bad recipe file says so on its own page.

**When it cannot be reached** the last copy is used, with its date. Without
one the page says so. Neither is an error status: a brewery without internet
is an ordinary state. The copies are in memory, so a restart forgets them.
"""

from __future__ import annotations

import json
import re
import threading
import time
import unicodedata
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Annotated, Any, Callable, Dict, List, Literal, Optional
from urllib.parse import quote, urlencode, urlparse

import requests
from pydantic import (
    BaseModel, ConfigDict, Field, StringConstraints, ValidationError, field_validator,
)
from sqlalchemy.orm import Session, joinedload

import Database.Models as models
from config import settings
from logger_config import get_logger
from modules import recipe_service
from modules.shared_recipe_format import (
    FORMAT_VERSION,
    LICENCE,
    MAX_RECIPE_BYTES,
    SLUG_MAX,
    SLUG_RE,
    InvalidSharedRecipe,
    PublishedDate,
    SharedRecipe,
    SharedStyle,
    Slug,
    Tag,
    Text60,
    Text80,
    Text120,
    _long_text,
    _number,
    as_document,
    calculated_figures,
    document_from_recipe,
    fingerprint,
    has_link,
    parse_document,
    recipe_from_document,
    shown_gravities,
)
from utils.safe_fetch import BlockedURLError, safe_get

logger = get_logger(__name__)

#: One request: seconds to connect, seconds between two pieces of the answer.
TIMEOUT = (3, 6)
#: And for the whole answer, however slowly it trickles in.
DEADLINE_SECONDS = 12.0
#: How long a copy is used before the server is asked whether it changed.
FRESH_SECONDS = 60 * 60
#: How long after a failure the address is left alone.
RETRY_SECONDS = 60
MAX_INDEX_BYTES = 4 * 1024 * 1024
MAX_INDEX_ENTRIES = 5000
MAX_RATINGS_BYTES = 256 * 1024
MAX_CACHED_RECIPES = 200
#: Names neither the version nor the install.
USER_AGENT = "HoppyBrew (+https://github.com/hoppybrew/hoppybrew)"

#: GitHub answers 414 to a longer address; browsers and proxies take this one.
MAX_SUBMIT_URL = 7500
SHARE_TEMPLATE = "share-recipe.yml"

Fetch = Callable[..., requests.Response]


# --------------------------------------------------------------------------
# Domain errors
# --------------------------------------------------------------------------


class SharedRecipesError(Exception):
    """A request this module refuses; ``detail`` is the sentence to show."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class SharedRecipesOff(SharedRecipesError):
    def __init__(self):
        super().__init__("Shared recipes are switched off on this server.")


class SharedRecipesUnavailable(SharedRecipesError):
    """The collection cannot be reached and there is no copy to use."""


class SharedRecipeNotFound(SharedRecipesError):
    def __init__(self):
        super().__init__("There is no shared recipe with this name.")


class SharedRecipeUnreadable(SharedRecipesError):
    """The file is there, but it is not a recipe this version can read."""


class SharingRefused(SharedRecipesError):
    """This recipe is not one to submit; the detail says why."""


# --------------------------------------------------------------------------
# The address
# --------------------------------------------------------------------------


def is_enabled() -> bool:
    return bool(settings.SHARED_RECIPES_URL)


def base_url() -> str:
    """The configured address, ending in ``/``; a refusal when it is unusable."""
    address = settings.SHARED_RECIPES_URL
    if not address:
        raise SharedRecipesOff()
    wrong = SharedRecipesUnavailable(
        "The address in HOPPYBREW_SHARED_RECIPES_URL is not a plain https address."
    )
    try:
        parsed = urlparse(address)
        port = parsed.port
    except ValueError:
        raise wrong from None
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or port not in (None, 443)
        or re.search(r"[\s\\]", address)
        or ".." in parsed.path
    ):
        raise wrong
    return address if address.endswith("/") else address + "/"


def _is_slug(slug: str) -> bool:
    return len(slug) <= SLUG_MAX and SLUG_RE.fullmatch(slug) is not None


def page_url(slug: str) -> str:
    """The recipe on the collection's own public page: the link of the credit."""
    return f"{base_url()}#{slug}"


# --------------------------------------------------------------------------
# Fetching
# --------------------------------------------------------------------------


class _FetchFailed(Exception):
    """No usable answer. ``str()`` is for the log, not for the page."""


class _NotThere(_FetchFailed):
    """The server answered that there is no such file."""


def _http_get(url: str, headers: Dict[str, str]) -> requests.Response:
    """The one place a request leaves from. Tests replace it."""
    return safe_get(url, max_redirects=0, timeout=TIMEOUT, stream=True, headers=headers)


@dataclass
class _Download:
    body: Optional[bytes]  # None: 304, the copy we have is still the file
    etag: Optional[str] = None


def _read_capped(response: requests.Response, limit: int) -> bytes:
    encoding = (response.headers.get("Content-Encoding") or "identity").lower()
    if encoding != "identity":
        # Asked not to compress. A compressed answer could unpack to any size.
        raise _FetchFailed(f"unexpected Content-Encoding {encoding!r}")
    declared = response.headers.get("Content-Length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise _FetchFailed(f"answer of {declared} bytes, limit {limit}")
    deadline = time.monotonic() + DEADLINE_SECONDS
    pieces: List[bytes] = []
    size = 0
    for piece in response.iter_content(16 * 1024):
        size += len(piece)
        if size > limit:
            raise _FetchFailed(f"answer larger than {limit} bytes")
        if time.monotonic() > deadline:
            raise _FetchFailed("answer took too long")
        pieces.append(piece)
    return b"".join(pieces)


def _download(url: str, limit: int, etag: Optional[str]) -> _Download:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
        "Accept-Encoding": "identity",
    }
    if etag:
        headers["If-None-Match"] = etag
    try:
        response = _http_get(url, headers)
        try:
            if response.status_code == 304 and etag:
                return _Download(None, etag)
            if response.status_code in (404, 410):
                raise _NotThere(f"HTTP {response.status_code}")
            if response.status_code != 200:
                raise _FetchFailed(f"HTTP {response.status_code}")
            body = _read_capped(response, limit)
            tag = response.headers.get("ETag")
            # Sent back as a header next time, so only what an ETag looks like.
            if tag and not re.fullmatch(r'(?:W/)?"[\x21\x23-\x7e]{0,200}"', tag):
                tag = None
            return _Download(body, tag)
        finally:
            response.close()
    except BlockedURLError as exc:
        raise _FetchFailed(f"refused: {exc}") from exc
    except (requests.RequestException, OSError) as exc:
        raise _FetchFailed(type(exc).__name__) from exc


def _parse_json(body: bytes) -> Any:
    def refuse(constant: str):
        raise ValueError(f"{constant} is not JSON")

    try:
        return json.loads(body.decode("utf-8"), parse_constant=refuse)
    except (ValueError, RecursionError) as exc:
        raise _FetchFailed("not a JSON file") from exc


# --------------------------------------------------------------------------
# The cache
# --------------------------------------------------------------------------


@dataclass
class _Copy:
    """One file as last read: its value, and when the server last vouched for it."""

    value: Any = None
    etag: Optional[str] = None
    checked: float = 0.0  # time.monotonic()
    fetched_at: Optional[datetime] = None
    failed: float = 0.0
    lock: threading.Lock = field(default_factory=threading.Lock)


@dataclass
class _Read:
    value: Any
    fetched_at: datetime
    fresh: bool  # False: the address did not answer, this is the last copy


_copies: "OrderedDict[str, _Copy]" = OrderedDict()
_copies_lock = threading.Lock()


def clear_cache() -> None:
    with _copies_lock:
        _copies.clear()


def _copy_of(url: str) -> _Copy:
    with _copies_lock:
        copy = _copies.get(url)
        if copy is None:
            copy = _copies[url] = _Copy()
            while len(_copies) > MAX_CACHED_RECIPES:
                _copies.popitem(last=False)
        else:
            _copies.move_to_end(url)
        return copy


def _is_fresh(copy: _Copy) -> bool:
    return copy.fetched_at is not None and time.monotonic() - copy.checked < FRESH_SECONDS


def _read(url: str, limit: int, parse: Callable[[bytes], Any]) -> _Read:
    """The file at ``url``, from the copy or the network, parsed by ``parse``.

    One request at a time for each file. While somebody else is asking, a
    reader who has a copy gets it at once, and one who has none waits.
    Raises :class:`_FetchFailed` when there is neither an answer nor a copy.
    """
    copy = _copy_of(url)
    if _is_fresh(copy):
        return _Read(copy.value, copy.fetched_at, True)
    if not copy.lock.acquire(blocking=copy.fetched_at is None):
        return _Read(copy.value, copy.fetched_at, True)
    try:
        if _is_fresh(copy):
            return _Read(copy.value, copy.fetched_at, True)
        if copy.failed and time.monotonic() - copy.failed < RETRY_SECONDS:
            if copy.fetched_at is None:
                raise _FetchFailed("failed a moment ago")
            return _Read(copy.value, copy.fetched_at, False)
        try:
            answer = _download(url, limit, copy.etag if copy.fetched_at else None)
            if answer.body is not None:
                copy.value = parse(answer.body)
                copy.etag = answer.etag
        except _NotThere:
            # Taken away, not out of reach: the old copy goes with it.
            copy.fetched_at, copy.value, copy.etag = None, None, None
            copy.failed = time.monotonic()
            logger.warning("Shared recipes: %s is not there", url)
            raise
        except _FetchFailed as exc:
            copy.failed = time.monotonic()
            logger.warning("Shared recipes: %s could not be read: %s", url, exc)
            if copy.fetched_at is None:
                raise
            return _Read(copy.value, copy.fetched_at, False)
        copy.checked = time.monotonic()
        copy.fetched_at = datetime.now(timezone.utc)
        copy.failed = 0.0
        return _Read(copy.value, copy.fetched_at, True)
    finally:
        copy.lock.release()


# --------------------------------------------------------------------------
# The index
# --------------------------------------------------------------------------


_Average = _number(1, 5)
_Count = Annotated[int, Field(ge=1, le=10_000_000)]


def _day(value: Any) -> Optional[date]:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


class RatingSummary(BaseModel):
    """What the people who brewed a recipe gave it, 1 to 5."""

    model_config = ConfigDict(extra="ignore", strict=True)

    average: _Average
    count: _Count
    # When the last of them were sent, newest first (at most 50): "Trending".
    dates: List[PublishedDate] = Field(default_factory=list)

    @field_validator("dates", mode="before")
    @classmethod
    def _readable_dates(cls, value: Any) -> List[str]:
        """Those that are dates: a bad one must not take the rating with it."""
        if not isinstance(value, list):
            return []
        return [text for text in value[:50] if _day(text) is not None]


class RatingNote(BaseModel):
    """One brewer's note. The collection publishes it once a person read it."""

    model_config = ConfigDict(extra="ignore", strict=True)

    by: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
    score: Annotated[int, Field(ge=1, le=5)]
    date: PublishedDate
    note: _long_text(500)


class Ratings(BaseModel):
    """``ratings/<slug>.json``."""

    model_config = ConfigDict(extra="ignore", strict=True)

    slug: Slug
    # How many gave 1, 2, 3, 4 and 5.
    scores: Annotated[List[Annotated[int, Field(ge=0)]], Field(min_length=5, max_length=5)]
    notes: List[RatingNote] = Field(default_factory=list)

    @field_validator("notes", mode="before")
    @classmethod
    def _readable_notes(cls, value: Any) -> Any:
        """A note that breaks a rule is left out; the others stay."""
        if not isinstance(value, list):
            return []
        kept = []
        for row in value[:50]:
            try:
                kept.append(RatingNote.model_validate(row))
            except ValidationError:
                logger.warning("Shared recipes: a rating's note is left out")
        return kept


class IndexEntry(BaseModel):
    """One recipe in ``index.json``: what a card, the search and the filters need."""

    model_config = ConfigDict(extra="ignore", strict=True)

    slug: Slug
    path: Annotated[str, StringConstraints(max_length=100)]
    name: Text80
    beverage_type: Literal["beer", "cider"]
    style: Optional[SharedStyle] = None
    author: Text60
    licence: Literal[LICENCE]
    summary: _long_text(320)
    brewed: Literal["yes", "not yet"]
    date_added: PublishedDate
    tags: Annotated[List[Tag], Field(max_length=10)] = Field(default_factory=list)
    ingredients: Annotated[List[Text120], Field(max_length=151)] = Field(default_factory=list)
    batch_size_l: _number(0.5, 5000)
    og: _number(1.0, 1.2)
    fg: _number(0.98, 1.2)
    abv_percent: _number(0, 25)
    ibu: Optional[_number(0, 250)] = None
    colour_ebc: Optional[_number(0, 300)] = None
    rating: Optional[RatingSummary] = None

    @field_validator("rating", mode="before")
    @classmethod
    def _readable_rating(cls, value: Any) -> Any:
        """A rating that cannot be read must not take the recipe with it."""
        if value is None:
            return None
        try:
            return RatingSummary.model_validate(value)
        except ValidationError:
            logger.warning("Shared recipes: a rating in the index is left out")
            return None

    @classmethod
    def read(cls, data: Any) -> "IndexEntry":
        entry = cls.model_validate(data)
        if entry.path != f"recipes/{entry.slug}.json":
            raise ValueError("its path is not its own file")
        return entry


def _parse_index(body: bytes) -> List[IndexEntry]:
    data = _parse_json(body)
    if not isinstance(data, dict) or not isinstance(data.get("recipes"), list):
        raise _FetchFailed("index.json is not an index")
    version = data.get("format_version")
    if type(version) is not int or version != FORMAT_VERSION:
        raise _FetchFailed(f"index format {version!r}, this version reads {FORMAT_VERSION}")
    entries: Dict[str, IndexEntry] = {}
    skipped = 0
    for number, row in enumerate(data["recipes"][:MAX_INDEX_ENTRIES], start=1):
        try:
            entry = IndexEntry.read(row)
            if entry.slug in entries:
                raise ValueError("a second recipe with the same slug")
            entries[entry.slug] = entry
        except (ValidationError, ValueError) as exc:
            skipped += 1
            if skipped <= 20:
                # The reason only: what the entry says is somebody else's text.
                reason = (
                    ", ".join(".".join(map(str, e["loc"])) + ": " + e["type"] for e in exc.errors()[:3])
                    if isinstance(exc, ValidationError) else str(exc)
                )
                logger.warning("Shared recipes: entry %d of the index is skipped: %s", number, reason)
    if skipped > 20:
        logger.warning("Shared recipes: %d entries of the index are skipped", skipped)
    return list(entries.values())


@dataclass
class Index:
    """The collection as this server sees it now.

    ``status`` is ``fresh``, ``cached`` (the address did not answer: the last
    copy), ``unavailable`` (nor is there a copy) or ``off``. ``message`` is a
    sentence for the page in every state but ``fresh``.
    """

    status: str
    entries: List[IndexEntry] = field(default_factory=list)
    fetched_at: Optional[datetime] = None
    message: Optional[str] = None


def load_index() -> Index:
    """The index, fetched when the copy is old. Never raises."""
    if not is_enabled():
        return Index("off", message=SharedRecipesOff().detail)
    try:
        read = _read(base_url() + "index.json", MAX_INDEX_BYTES, _parse_index)
    except SharedRecipesError as exc:
        logger.warning("Shared recipes: %s", exc.detail)
        return Index("unavailable", message=exc.detail)
    except _FetchFailed:
        return Index(
            "unavailable",
            message="The shared recipes cannot be reached right now. Your own "
            "recipes are not affected. Try again in a few minutes.",
        )
    if read.fresh:
        return Index("fresh", read.value, read.fetched_at)
    return Index(
        "cached", read.value, read.fetched_at,
        "The shared recipes cannot be reached right now. This is the last copy.",
    )


def read_beside(name: str, limit: int, parse: Callable[[Any], Any]) -> Index:
    """Another JSON file of the collection, read the way the index is.

    ``parse`` gets the file's content and returns the entries; it raises
    ``ValueError`` when the file is not what it should be. Never raises.
    """
    def parsed(body: bytes) -> Any:
        try:
            return parse(_parse_json(body))
        except ValueError as exc:
            raise _FetchFailed(f"{name}: {exc}") from exc

    if not is_enabled():
        return Index("off")
    try:
        read = _read(base_url() + name, limit, parsed)
    except (SharedRecipesError, _FetchFailed):
        return Index("unavailable")
    return Index("fresh" if read.fresh else "cached", read.value, read.fetched_at)


# --------------------------------------------------------------------------
# List, search, sort
# --------------------------------------------------------------------------


def fold(text: str) -> str:
    """Lower case, without accents and with single spaces: "Kölsch " -> "kolsch"."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(plain.casefold().split())


def _haystack(entry: IndexEntry) -> str:
    style = f"{entry.style.name} {entry.style.code or ''}" if entry.style else ""
    return fold(" ".join(
        [entry.name, entry.author, style, entry.summary, *entry.tags, *entry.ingredients]
    ))


def _best_rated(entry: IndexEntry) -> float:
    """Highest first; a recipe nobody rated goes last.

    A single 5 must not beat ten that are nearly all 5: each recipe starts
    with three imaginary ratings of 3.5, which real ones soon outweigh.
    """
    if entry.rating is None:
        return 1.0
    total = entry.rating.average * entry.rating.count + 3 * 3.5
    return -total / (entry.rating.count + 3)


def _rated_within(entry: IndexEntry, days: int) -> int:
    """How many of the last ratings of a recipe are at most ``days`` old."""
    if entry.rating is None:
        return 0
    since = datetime.now(timezone.utc).date() - timedelta(days=days)
    return sum(1 for text in entry.rating.dates if _day(text) >= since)


#: "Trending" is offered once this many recipes were rated in the last 90 days:
#: with fewer it would be the list of the one or two recipes that were.
TRENDING_MIN_RECIPES = 3


def _has_trending(entries: List[IndexEntry]) -> bool:
    return sum(1 for e in entries if _rated_within(e, 90)) >= TRENDING_MIN_RECIPES


def _trending(entry: IndexEntry) -> Any:
    """Most rated this month first, then in three months, then the best rated."""
    return -_rated_within(entry, 30), -_rated_within(entry, 90), _best_rated(entry)


SORTS: Dict[str, Callable[[IndexEntry], Any]] = {
    # Newest first; the date is ISO, so its digits sort as they read.
    "newest": lambda e: -int(e.date_added.replace("-", "")),
    "best_rated": _best_rated,
    "trending": _trending,
    "name": lambda e: 0,
    "abv_high": lambda e: -e.abv_percent,
    "abv_low": lambda e: e.abv_percent,
    # A recipe without the figure (a cider) goes last.
    "ibu_high": lambda e: -e.ibu if e.ibu is not None else 1,
    "colour_low": lambda e: e.colour_ebc if e.colour_ebc is not None else 1e6,
}
SortName = Literal[
    "newest", "best_rated", "trending", "name", "abv_high", "abv_low", "ibu_high",
    "colour_low",
]


def list_recipes(
    *,
    search: Optional[str] = None,
    beverage_type: Optional[str] = None,
    style: Optional[str] = None,
    sort: str = "newest",
) -> Dict[str, Any]:
    """The collection, filtered and sorted, with its state. Never raises.

    Every word of ``search`` must occur somewhere: in the name, the author, the
    style, the summary, the tags or the ingredients. ``styles`` lists the
    styles of the chosen type, for the filter. ``trending`` says whether that
    sort means something yet; until it does, asking for it gives the newest.
    """
    index = load_index()
    trending = _has_trending(index.entries)
    if sort == "trending" and not trending:
        sort = "newest"
    of_type = [e for e in index.entries if beverage_type in (None, e.beverage_type)]
    wanted_style = fold(style or "")
    words = fold(search or "").split()
    found = [
        entry for entry in of_type
        if (not wanted_style or (entry.style and fold(entry.style.name) == wanted_style))
        and all(word in _haystack(entry) for word in words)
    ]
    found.sort(key=lambda e: (SORTS.get(sort, SORTS["newest"])(e), fold(e.name)))
    return {
        "status": index.status,
        "message": index.message,
        "fetched_at": index.fetched_at,
        "total": len(index.entries),
        "beverage_types": sorted({e.beverage_type for e in index.entries}),
        "styles": sorted({e.style.name for e in of_type if e.style}, key=fold),
        "trending": trending,
        "items": found,
    }


# --------------------------------------------------------------------------
# One recipe
# --------------------------------------------------------------------------


@dataclass
class SharedRecipeRead:
    recipe: SharedRecipe
    url: str
    status: str  # fresh | cached
    fetched_at: datetime
    # From the index; None when nobody has rated it.
    rating: Optional[RatingSummary] = None


def _parse_recipe(body: bytes) -> SharedRecipe:
    try:
        recipe = parse_document(_parse_json(body))
        # The figures are this app's own, so that the page and a copy agree
        # whatever the file says.
        recipe.calculated = type(recipe.calculated)(**calculated_figures(recipe))
        return recipe
    except InvalidSharedRecipe as exc:
        raise _FetchFailed(f"not a valid recipe ({len(exc.problems)} problem(s))") from exc


def get_recipe(slug: str) -> SharedRecipeRead:
    """One recipe of the collection, by its slug.

    Only a slug that is in the index: a recipe that was taken off the
    collection is gone from here as soon as the index says so.
    """
    if not _is_slug(slug):
        raise SharedRecipeNotFound()
    index = load_index()
    if index.status == "off":
        raise SharedRecipesOff()
    if index.status == "unavailable":
        raise SharedRecipesUnavailable(index.message or "")
    entry = next((entry for entry in index.entries if entry.slug == slug), None)
    if entry is None:
        raise SharedRecipeNotFound()
    url = f"{base_url()}recipes/{slug}.json"
    unreadable = SharedRecipeUnreadable(
        "This recipe cannot be read right now. The others are not affected."
    )
    try:
        read = _read(url, MAX_RECIPE_BYTES, _parse_recipe)
    except _FetchFailed as exc:
        raise unreadable from exc
    if read.value.slug != slug:
        logger.warning("Shared recipes: the file of %s holds another recipe", slug)
        raise unreadable
    fresh = read.fresh and index.status == "fresh"
    return SharedRecipeRead(
        read.value, page_url(slug), "fresh" if fresh else "cached", read.fetched_at,
        entry.rating,
    )


def _parse_ratings(body: bytes) -> Ratings:
    try:
        return Ratings.model_validate(_parse_json(body))
    except ValidationError as exc:
        raise _FetchFailed("not a ratings file") from exc


def get_ratings(shared: SharedRecipeRead) -> Optional[Ratings]:
    """The scores and notes of a recipe that has been rated.

    None when it has not, and also when the file cannot be read: the average
    comes from the index, and a page must not fail over its notes.
    """
    if shared.rating is None:
        return None
    slug = shared.recipe.slug
    try:
        read = _read(f"{base_url()}ratings/{slug}.json", MAX_RATINGS_BYTES, _parse_ratings)
    except _FetchFailed:
        return None
    return read.value if read.value.slug == slug else None


# --------------------------------------------------------------------------
# Copy to my recipes
# --------------------------------------------------------------------------


def _guide_key(name: Optional[str]) -> str:
    """"BJCP Cider 2025" -> "bjcp cider": the guideline whatever its year."""
    return fold(re.sub(r"\b(?:19|20)\d\d\b", " ", name or ""))


def match_style(db: Session, style: Optional[SharedStyle], beverage_type: str):
    """The installed style a shared recipe's style is, or None.

    By name, in the same guideline if it is installed (this year's edition or
    another), else in any; failing that by code within the same guideline.
    Never a guess: without either, the copy has no style and says which one it
    was written for.
    """
    if style is None:
        return None
    rows = (
        db.query(models.BeerStyle)
        .options(joinedload(models.BeerStyle.guideline_source))
        .filter(models.BeerStyle.beverage_type == beverage_type)
        .order_by(models.BeerStyle.id)
        .all()
    )
    guide = _guide_key(style.guide)

    def in_guide(row) -> bool:
        source = row.guideline_source
        return bool(guide) and source is not None and _guide_key(source.name) == guide

    named = [row for row in rows if fold(row.name) == fold(style.name)]
    for row in named:
        if in_guide(row):
            return row
    if named:
        return named[0]
    if style.code:
        for row in rows:
            if in_guide(row) and fold(row.style_code or "") == fold(style.code):
                return row
    return None


def _free_name(db: Session, name: str) -> str:
    taken = (
        db.query(models.Recipes.id).filter(models.Recipes.name == name).first() is not None
    )
    return recipe_service.free_clone_name(db, name) if taken else name


def _source_of(document: SharedRecipe, url: str, today: date) -> Dict[str, Any]:
    """``recipes.shared_source`` for a copy of ``document``."""
    data = as_document(document)
    kept = ("slug", "name", "author", "licence", "description", "brewed", "tags",
            "style", "based_on", "mash", "water")
    source = {key: data[key] for key in kept if data.get(key)}
    source.update(url=url, copied_on=today.isoformat())
    source["fingerprint"] = _copy_fingerprint(document, source)
    return source


def _copy_fingerprint(document: SharedRecipe, source: Dict[str, Any]) -> str:
    """The fingerprint an unchanged copy has when it is exported again."""
    body = recipe_from_document(document)
    row = SimpleNamespace(
        **{name: getattr(body, name) for name in type(body).model_fields},
        equipment=None, style=None, shared_source=source,
    )
    return fingerprint(document_from_recipe(
        row, author=document.author, description=document.description,
        brewed=False, today=date(2000, 1, 1),
    ))


def copy_recipe(db: Session, slug: str, owner_id: Optional[int]):
    """Create an ordinary recipe from a shared one, owned by ``owner_id``; commit.

    Through ``recipe_service.create_recipe``, as every new recipe is made, with
    the figures worked out in the same transaction. The credit is written to
    ``shared_source``, and the author to ``brewer``.
    """
    shared = get_recipe(slug)
    document = shared.recipe
    style = match_style(db, document.style, document.beverage_type)
    body = recipe_from_document(
        document,
        name=_free_name(db, document.name),
        style_id=style.id if style else None,
    )
    return recipe_service.create_recipe(
        db, body, owner_id,
        shared_source=_source_of(document, shared.url, date.today()),
        computed=True,
    )


# --------------------------------------------------------------------------
# Share one of my recipes
# --------------------------------------------------------------------------


def new_issue_url() -> Optional[str]:
    """The submission form of the collection, when the address says where it is.

    ``https://<owner>.github.io/<repo>/`` is published from
    ``github.com/<owner>/<repo>``. Any other address: None, and the page
    offers the text and the file only.
    """
    try:
        parsed = urlparse(base_url())
    except SharedRecipesError:
        return None
    host = re.fullmatch(r"([a-z0-9](?:[a-z0-9-]{0,38}))\.github\.io", parsed.hostname or "")
    path = re.fullmatch(r"/([A-Za-z0-9._-]{1,100})/", parsed.path)
    if not host or not path:
        return None
    return (
        f"https://github.com/{host.group(1)}/{path.group(1)}/issues/new"
        f"?template={SHARE_TEMPLATE}"
    )


def _was_brewed(db: Session, recipe: "models.Recipes") -> bool:
    """Whether a batch of this recipe got past planning."""
    snapshots = db.query(models.Recipes.id).filter(
        models.Recipes.origin_recipe_id == recipe.id
    )
    statuses = (
        db.query(models.Batches.status)
        .filter(models.Batches.recipe_id.in_(snapshots))
        .all()
    )
    return any((status or "planning").lower() not in ("planning", "planned") for (status,) in statuses)


def _names_of(user: Optional["models.Users"]) -> set:
    if user is None:
        return set()
    return {fold(name) for name in (user.username, user.full_name) if name}


def _based_on(source: Dict[str, Any]) -> Dict[str, Any]:
    return {
        key: source[key] for key in ("name", "author", "licence", "url") if source.get(key)
    }


def share_recipe(
    db: Session,
    recipe_id: int,
    user: Optional["models.Users"],
    *,
    author: Optional[str] = None,
    description: Optional[str] = None,
    include_notes: bool = False,
    brewed: Optional[bool] = None,
    confirmed: bool = False,
) -> Dict[str, Any]:
    """Exactly what submitting this recipe would make public. Sends nothing.

    Called once to open the dialog, with the choices left out so they get
    their starting values, and again on every change. ``text`` is the file,
    word for word. ``submit_url`` opens the collection's form with the file
    filled in; it is there once nothing is missing and, for a recipe that
    seems to be somebody else's, once ``confirmed`` says it is not. The person
    submits the form themselves, signed in to GitHub as themselves.

    A copy of a shared recipe that was not changed is refused: it is in the
    collection already. A changed one is an adaptation: it goes out under the
    new author's name with the original's credit in ``based_on``, which the
    licence asks for and which cannot be edited here.
    """
    if not is_enabled():
        raise SharedRecipesOff()
    recipe = recipe_service.get_recipe(db, recipe_id)
    if recipe.is_batch:
        raise SharingRefused(
            "This is the copy a batch was brewed from. Share the recipe it came from instead."
        )
    source = recipe.shared_source or {}
    based_on = _based_on(source) or None
    if based_on and not {"name", "author", "licence"} <= based_on.keys():
        raise SharingRefused(
            "This recipe was copied from the shared recipes, but its credit is "
            "incomplete, so it cannot be shared again."
        )

    mine = _names_of(user)
    written_by = None  # somebody else's name on the recipe
    if not based_on:
        if recipe.brewer and fold(recipe.brewer) and fold(recipe.brewer) not in mine:
            written_by = recipe.brewer.strip()
        elif recipe.owner is not None and user is not None and recipe.owner_id != user.id:
            written_by = recipe.owner.full_name
    if author is None:
        author = user.full_name if user is not None else ""
        if "@" in author:  # an e-mail address used as a username is not a credit
            author = ""
    if description is None:
        description = source.get("description") or ""
    if brewed is None:
        brewed = _was_brewed(db, recipe)

    problems: List[str] = []
    if not author.strip():
        problems.append("Fill in the name to credit.")
    if not description.strip():
        problems.append("Write a short description.")
    if based_on and fold(recipe.name or "") == fold(based_on["name"]):
        # The collection takes a name once, and refuses it after the form.
        problems.append(
            "Give your version a name of its own: close this, choose Edit and change the name."
        )
    document = None
    try:
        document = document_from_recipe(
            recipe,
            # A placeholder while a box is empty, so that the rest can be shown.
            author=author.strip() or "-",
            description=description.strip().replace("\r\n", "\n") or "-",
            brewed=brewed,
            today=date.today(),
            include_notes=include_notes,
            based_on=based_on,
        )
        if has_link(document):
            problems.append("Take the links out: shared recipes are plain text.")
    except InvalidSharedRecipe as exc:
        problems.extend(exc.problems)
    if document is not None and source.get("fingerprint") == fingerprint(document):
        raise SharingRefused(
            f"This is a copy of \"{source.get('name')}\" by {source.get('author')}, "
            "and it has not been changed, so it is in the shared recipes already."
        )

    data = as_document(document) if document is not None else None
    if data is not None and not author.strip():
        data["author"] = ""
    if data is not None and not description.strip():
        data["description"] = ""
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n" if data else None
    if text and len(text.encode("utf-8")) > MAX_RECIPE_BYTES:
        problems.append("The recipe is too long to share. Leave the notes out or shorten them.")
    form = new_issue_url()
    ready = not problems and (written_by is None or confirmed)
    submit_url, too_long = None, False
    if ready and form:
        compact = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
        filled = form + "&" + urlencode(
            {"title": f"Recipe: {data['name']}", "credit": data["author"], "recipe": compact},
            quote_via=quote,
        )
        too_long = len(filled) > MAX_SUBMIT_URL
        submit_url = None if too_long else filled
    return {
        "author": author,
        "description": description,
        "brewed": brewed,
        "include_notes": include_notes,
        "has_notes": bool(
            (recipe.notes or "").strip()
            or any((row.notes or "").strip()
                   for rows in (recipe.hops, recipe.fermentables, recipe.miscs, recipe.yeasts)
                   for row in rows)
        ),
        "written_by": written_by,
        "based_on": based_on,
        "problems": problems,
        "ready": ready,
        "document": data,
        "text": text,
        "file_name": f"{data['slug']}.json" if data else None,
        "form_url": form if ready else None,
        "submit_url": submit_url,
        "too_long": too_long,
    }


__all__ = [
    "Index", "IndexEntry", "SharedRecipeRead", "SharedRecipesError", "SharedRecipesOff",
    "SharedRecipesUnavailable", "SharedRecipeNotFound", "SharedRecipeUnreadable",
    "SharingRefused", "SORTS", "SortName", "clear_cache", "copy_recipe", "get_recipe",
    "is_enabled", "list_recipes", "load_index", "match_style", "share_recipe",
    "shown_gravities",
]
