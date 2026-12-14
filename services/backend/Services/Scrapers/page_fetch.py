"""One product page at a time, fetched as politely as a catalogue scrape (#722).

"Refresh details" on the product page, "Add from URL" and "Refresh missing
images" each fetch a shop's product page on request. They used to call
``safe_get`` with their own ``HoppyBrew/1.0`` User-Agent, ignoring the
shop's robots.txt and pace. ``polite_page_get`` takes the same arguments as
``safe_get`` and goes through a ``PoliteFetcher`` instead:

* the shared User-Agent (``polite_fetcher.USER_AGENT``); a caller's own
  User-Agent header is ignored;
* the shop's robots.txt: a page it disallows is not requested;
* the shop's delay -- the larger of its scraper's delay, its robots.txt
  ``Crawl-delay`` and the fetcher's floor -- between two requests to it, also
  across calls: one fetcher per shop is kept for ``FETCHER_TTL_SECONDS``,
  after which robots.txt is read again;
* the SSRF egress guard, as before.

It does not retry: a person is waiting for the answer. An HTTP error comes
back as a response with that status, as ``safe_get`` did, so the callers'
error handling is unchanged; a URL the egress guard refuses still raises
``BlockedURLError``; a page robots.txt disallows raises ``DisallowedByRobots``.
"""

from __future__ import annotations

import threading
import time
from typing import Callable, Dict, Optional, Tuple
from urllib.parse import urlparse

from Services.Scrapers.polite_fetcher import (
    DisallowedByRobots,
    FetchError,
    PoliteFetcher,
)
from utils.safe_fetch import BlockedURLError, _validate_url

__all__ = ["polite_page_get", "DisallowedByRobots", "reset"]

DEFAULT_DELAY_SECONDS = 2.0
# How long a shop's fetcher (its robots.txt and its last request time) is kept.
FETCHER_TTL_SECONDS = 3600.0


def shop_delay_seconds(url: str) -> float:
    """The delay of the registered scraper whose shop serves ``url`` (a
    plugin names its scrapers' hosts; modules/plugins.py), else the default."""
    from modules.plugins import get_registry

    found = get_registry().scraper_for_url(url)
    if found is None:
        return DEFAULT_DELAY_SECONDS
    return float(found.default_config.get("rate_limit_seconds") or DEFAULT_DELAY_SECONDS)


class _ShopFetcher:
    def __init__(self, fetcher: PoliteFetcher, created: float):
        self.fetcher = fetcher
        self.created = created
        self.lock = threading.Lock()


FetcherFactory = Callable[[str, float], PoliteFetcher]


def _default_factory(origin: str, delay_seconds: float) -> PoliteFetcher:
    # No retries and no give-up count: one page, and a person waiting.
    return PoliteFetcher(
        origin, delay_seconds=delay_seconds, backoff=(), max_consecutive_errors=10**9,
    )


_fetchers: Dict[str, _ShopFetcher] = {}
_registry_lock = threading.Lock()
_factory: FetcherFactory = _default_factory
_clock: Callable[[], float] = time.monotonic


def reset(factory: Optional[FetcherFactory] = None, clock: Optional[Callable[[], float]] = None) -> None:
    """Forget every shop's fetcher; tests hand in a fixture-backed factory."""
    global _factory, _clock
    with _registry_lock:
        for shop in _fetchers.values():
            shop.fetcher.close()
        _fetchers.clear()
        _factory = factory or _default_factory
        _clock = clock or time.monotonic


def _origin(url: str) -> Tuple[str, str]:
    parsed = urlparse(url)
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}", parsed.netloc.lower()


def _shop_fetcher(url: str) -> _ShopFetcher:
    origin, key = _origin(url)
    now = _clock()
    with _registry_lock:
        shop = _fetchers.get(key)
        if shop is None or now - shop.created > FETCHER_TTL_SECONDS:
            if shop is not None:
                shop.fetcher.close()
            shop = _ShopFetcher(_factory(origin, shop_delay_seconds(url)), now)
            _fetchers[key] = shop
        return shop


class _StatusOnly:
    """The answer to a page that failed with an HTTP status."""

    def __init__(self, status: int):
        self.status_code = status
        self.text = ""
        self.content = b""
        self.headers: dict = {}


def polite_page_get(url: str, *, timeout: float = 12, headers: Optional[dict] = None, **_ignored):
    """GET one shop page politely; a drop-in for ``safe_get``'s use here.

    ``headers`` may name an ``Accept``; its User-Agent is not used.
    """
    # Refused before robots.txt is asked for, so a private address is still
    # "URL not allowed" and not a robots.txt answer.
    _validate_url(url)
    accept = (headers or {}).get("Accept") or "text/html,application/xhtml+xml"
    shop = _shop_fetcher(url)
    with shop.lock:
        shop.fetcher.timeout = timeout
        try:
            return shop.fetcher.get(url, accept=accept)
        except DisallowedByRobots:
            raise
        except FetchError as exc:
            if exc.status is not None:
                return _StatusOnly(exc.status)
            if exc.reason.startswith("blocked:"):
                raise BlockedURLError(exc.reason[len("blocked:"):].strip()) from exc
            raise
