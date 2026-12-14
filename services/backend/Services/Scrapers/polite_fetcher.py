"""The HTTP client every catalogue scraper fetches through (#690).

One fetcher per shop and per run, used from one thread, so its requests are
sequential. It is what makes the crawl polite:

* a fixed, generic User-Agent (``USER_AGENT``) -- no browser disguise, no
  names or e-mail addresses;
* robots.txt is read first and obeyed, its ``Crawl-delay`` included: the
  delay between two requests is the larger of the configured one and the
  shop's own, and never under ``MIN_DELAY_SECONDS``;
* a 429 or 5xx is retried after a back-off (``Retry-After`` when the shop
  sends one, else 5 s, 15 s, 45 s), and the run gives up with
  ``TooManyErrors`` once ``max_consecutive_errors`` requests in a row have
  failed, so a broken or blocking shop is not hammered;
* every request goes through the SSRF egress guard (``utils.safe_fetch``):
  the base URL is a setting the brewer can change.

Tests hand in a ``transport`` (any callable ``(url, headers, timeout, stream)
-> response``) and a ``sleep`` that records instead of sleeping, so no test
makes a live request or waits.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

from logger_config import get_logger
from utils.safe_fetch import BlockedURLError, guarded_session

logger = get_logger(__name__)

USER_AGENT = "HoppyBrew catalogue bot (personal use)"
# The issue's floor: at least 1.5 s between two requests to one shop.
MIN_DELAY_SECONDS = 1.5
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
BACKOFF_SECONDS = (5.0, 15.0, 45.0)
# A Retry-After longer than this is not waited for: the request fails.
MAX_RETRY_AFTER_SECONDS = 120.0


class FetchError(Exception):
    """One URL could not be fetched (after its retries)."""

    def __init__(self, url: str, reason: str, status: Optional[int] = None):
        super().__init__(f"{reason}: {url}")
        self.url = url
        self.reason = reason
        self.status = status


class DisallowedByRobots(FetchError):
    """robots.txt does not allow the URL; it is never requested."""

    def __init__(self, url: str):
        super().__init__(url, "disallowed by robots.txt")


class TooManyErrors(Exception):
    """Too many requests in a row failed: the run stops here."""


@dataclass
class FetchStats:
    requests: int = 0
    retries: int = 0
    failures: int = 0
    bytes: int = 0
    robots_blocked: int = 0
    statuses: Dict[int, int] = field(default_factory=dict)


Transport = Callable[..., object]


class PoliteFetcher:
    """Sequential, rate-limited, robots-aware GETs to one shop."""

    def __init__(
        self,
        base_url: str,
        *,
        delay_seconds: float = 2.0,
        timeout: float = 30.0,
        max_consecutive_errors: int = 5,
        transport: Optional[Transport] = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        backoff: tuple = BACKOFF_SECONDS,
        respect_robots: bool = True,
    ):
        self.base_url = base_url
        self.timeout = timeout
        self.max_consecutive_errors = max_consecutive_errors
        self._sleep = sleep
        self._clock = clock
        self._backoff = backoff
        self._session = None
        self._transport = transport or self._requests_transport
        self._last_request: Optional[float] = None
        self._consecutive_errors = 0
        self.stats = FetchStats()
        self.errors: List[dict] = []

        self._robots: Optional[RobotFileParser] = None
        self.crawl_delay: Optional[float] = None
        if respect_robots:
            self._load_robots()
        self.delay_seconds = max(
            MIN_DELAY_SECONDS, float(delay_seconds or 0), self.crawl_delay or 0.0
        )

    # ------------------------------------------------------------------
    # Transport
    # ------------------------------------------------------------------

    def _requests_transport(self, url, *, headers, timeout, stream=False):
        if self._session is None:
            self._session = guarded_session()
        return self._session.get(
            url, headers=headers, timeout=timeout, stream=stream,
            allow_redirects=True,
        )

    def close(self) -> None:
        if self._session is not None:
            self._session.close()
            self._session = None

    # ------------------------------------------------------------------
    # robots.txt
    # ------------------------------------------------------------------

    def _robots_url(self) -> str:
        parsed = urlparse(self.base_url)
        return f"{parsed.scheme}://{parsed.netloc}/robots.txt"

    def _load_robots(self) -> None:
        url = self._robots_url()
        parser = RobotFileParser()
        parser.set_url(url)
        try:
            response = self._send(url, accept="text/plain,*/*")
            status = getattr(response, "status_code", 0)
            if status in (401, 403):
                parser.disallow_all = True
            elif 400 <= status < 500:
                parser.allow_all = True
            elif status < 400:
                parser.parse(_text(response).splitlines())
            else:
                # A 5xx: robots.txt's own rule is "assume nothing is allowed".
                parser.disallow_all = True
        except Exception as exc:  # network trouble: be conservative
            logger.warning("Could not read %s: %s", url, exc)
            parser.disallow_all = True
        self._robots = parser
        delay = parser.crawl_delay(USER_AGENT)
        if delay is not None:
            try:
                self.crawl_delay = float(delay)
            except (TypeError, ValueError):
                self.crawl_delay = None

    def allowed(self, url: str) -> bool:
        if self._robots is None:
            return True
        return self._robots.can_fetch(USER_AGENT, url)

    # ------------------------------------------------------------------
    # Fetching
    # ------------------------------------------------------------------

    def _wait_turn(self) -> None:
        now = self._clock()
        if self._last_request is not None:
            wait = self.delay_seconds - (now - self._last_request)
            if wait > 0:
                self._sleep(wait)
        self._last_request = self._clock()

    def _send(self, url: str, *, accept: str, stream: bool = False):
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": accept,
            "Accept-Language": "*",
        }
        self._wait_turn()
        self.stats.requests += 1
        response = self._transport(
            url, headers=headers, timeout=self.timeout, stream=stream
        )
        status = int(getattr(response, "status_code", 0) or 0)
        self.stats.statuses[status] = self.stats.statuses.get(status, 0) + 1
        return response

    def get(
        self,
        url: str,
        *,
        accept: str = "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        stream: bool = False,
    ):
        """GET ``url`` politely. Returns the response (status < 400).

        Raises ``DisallowedByRobots`` without a request, ``FetchError`` when
        the URL fails, and ``TooManyErrors`` when it is the
        ``max_consecutive_errors``-th failure in a row.
        """
        url = urljoin(self.base_url, url)
        if not self.allowed(url):
            self.stats.robots_blocked += 1
            raise DisallowedByRobots(url)

        attempt = 0
        while True:
            try:
                response = self._send(url, accept=accept, stream=stream)
            except BlockedURLError as exc:
                raise self._failed(FetchError(url, f"blocked: {exc}"))
            except Exception as exc:  # connection reset, timeout, DNS...
                error = FetchError(url, f"{type(exc).__name__}: {exc}")
                if attempt < len(self._backoff):
                    self._back_off(attempt, None)
                    attempt += 1
                    continue
                raise self._failed(error)

            status = int(getattr(response, "status_code", 0) or 0)
            if status in RETRY_STATUSES and attempt < len(self._backoff):
                retry_after = _retry_after(response)
                if retry_after is not None and retry_after > MAX_RETRY_AFTER_SECONDS:
                    raise self._failed(FetchError(url, f"HTTP {status} (Retry-After {retry_after:.0f}s)", status))
                _close(response)
                self._back_off(attempt, retry_after)
                attempt += 1
                continue
            if status >= 400:
                _close(response)
                raise self._failed(FetchError(url, f"HTTP {status}", status))

            self._consecutive_errors = 0
            return response

    def get_text(self, url: str, **kwargs) -> str:
        response = self.get(url, **kwargs)
        text = _text(response)
        self.stats.bytes += len(text)
        return text

    def get_json(self, url: str):
        response = self.get(url, accept="application/json")
        self.stats.bytes += len(getattr(response, "content", b"") or b"")
        return response.json()

    def _back_off(self, attempt: int, retry_after: Optional[float]) -> None:
        self.stats.retries += 1
        wait = retry_after if retry_after is not None else self._backoff[attempt]
        self._sleep(max(wait, self.delay_seconds))
        # The back-off was the wait: the retry goes at once.
        self._last_request = None

    def _failed(self, error: FetchError) -> Exception:
        """Count a failure; past the limit the run stops (``TooManyErrors``)."""
        self.stats.failures += 1
        self._consecutive_errors += 1
        self.errors.append({"url": error.url, "error": error.reason})
        if self._consecutive_errors >= self.max_consecutive_errors:
            return TooManyErrors(
                f"{self._consecutive_errors} requests in a row failed; "
                f"last: {error.reason} ({error.url})"
            )
        return error


def _text(response) -> str:
    text = getattr(response, "text", None)
    if isinstance(text, str):
        return text
    content = getattr(response, "content", b"") or b""
    return content.decode("utf-8", errors="replace")


def _retry_after(response) -> Optional[float]:
    headers = getattr(response, "headers", None) or {}
    value = headers.get("Retry-After") if hasattr(headers, "get") else None
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return None


def _close(response) -> None:
    close = getattr(response, "close", None)
    if callable(close):
        try:
            close()
        except Exception:
            pass
