"""Where browsers report Content-Security-Policy violations (#574).

The CSP ships as ``Content-Security-Policy-Report-Only`` first
(utils/security_headers.py), so a source the policy forgot is *reported*, not
blocked. This endpoint turns each report into one log line, which is how the
owner finds out whether the policy is safe to enforce:

    CSP violation (report): directive=script-src-elem blocked=https://example.com/x.js page=/batches/12

Both report formats are accepted: the ``report-uri`` body
(``application/csp-report``, ``{"csp-report": {...}}``) that every browser
sends for the policy as shipped, and the Reporting API batch
(``application/reports+json``, a list of ``{"type": "csp-violation", "body":
{...}}``) that Chromium would send if the policy gained a ``report-to``
directive (see utils/security_headers.py for why it has none yet).

It has to be public -- a browser sends reports without the app's bearer token
(it does send the page's cookies, so Cloudflare Access lets them through) --
so it is careful about what it accepts and what it keeps:

* **Body capped** at ``MAX_REPORT_BYTES`` (16 KB; a real report is under 2 KB),
  read in chunks and abandoned past the cap.
* **Rate-limited** per client (slowapi, ``RATE_LIMIT``), and the *log* is
  budgeted on top: the same violation is logged once per ``REPEAT_WINDOW``
  and at most ``LOG_BUDGET`` lines per window in all, so neither a busy page
  nor a hostile client can flood the log.
* **No PII kept.** Only three things are logged: the violated directive, the
  blocked URI reduced to scheme, host and path (no query string, no fragment,
  no credentials; ``inline``/``eval``/``data`` as they are) and the document's
  path (no query string). No IP, no user agent, no code sample, no referrer.
* Always ``204``, whatever arrives: a browser does nothing with the answer,
  and a client probing it learns nothing.
"""

from __future__ import annotations

import json
import re
import threading
import time
from collections import OrderedDict
from typing import Iterable, Optional
from urllib.parse import urlsplit

from fastapi import APIRouter, Request, Response

from logger_config import get_logger
from rate_limit import limiter

logger = get_logger("csp")

router = APIRouter()

#: Registered path, under /api. main.py lists it as public (no token).
CSP_REPORT_PATH = "/csp-report"

MAX_REPORT_BYTES = 16 * 1024
RATE_LIMIT = "60/minute"
#: Reports per request that are looked at (a Reporting API batch is a list).
MAX_REPORTS_PER_BODY = 20

REPEAT_WINDOW = 3600.0
LOG_BUDGET = 100
_MAX_REMEMBERED = 1000

_DIRECTIVE_RE = re.compile(r"^[a-z][a-z-]{0,39}$")
_KEYWORDS = frozenset(
    {"inline", "eval", "wasm-eval", "self", "data", "blob", "trusted-types-policy",
     "trusted-types-sink", "about"}
)
_UNPRINTABLE = re.compile(r"[^\x21-\x7e]")


def _clean(value: str, limit: int = 200) -> str:
    """Printable ASCII only (no spaces, no newlines: nothing can forge a log
    line), truncated."""
    return _UNPRINTABLE.sub("", value)[:limit]


def _directive(report: dict) -> str:
    raw = report.get("effectiveDirective") or report.get("effective-directive") \
        or report.get("violated-directive") or report.get("violatedDirective") or ""
    if not isinstance(raw, str):
        return "unknown"
    # The legacy format's violated-directive can carry the whole directive
    # value ("script-src-elem 'self' ..."); only its name is wanted.
    name = raw.strip().split(" ", 1)[0].lower()
    return name if _DIRECTIVE_RE.match(name) else "unknown"


def _blocked(report: dict) -> str:
    raw = report.get("blockedURL") or report.get("blocked-uri") or ""
    if not isinstance(raw, str) or not raw.strip():
        return "none"
    raw = raw.strip()
    if raw.lower() in _KEYWORDS:
        return raw.lower()
    try:
        parts = urlsplit(raw)
    except ValueError:
        return "unparseable"
    scheme = (parts.scheme or "").lower()
    if scheme in ("http", "https", "ws", "wss"):
        host = parts.hostname or ""
        port = f":{parts.port}" if parts.port else ""
        return _clean(f"{scheme}://{host}{port}{parts.path}")
    if scheme:
        # data:, blob:, chrome-extension:, ... -- the scheme says enough, and
        # the rest can be a whole document.
        return _clean(scheme + ":", 40)
    return "unparseable"


def _page(report: dict) -> str:
    raw = report.get("documentURL") or report.get("document-uri") or ""
    if not isinstance(raw, str) or not raw:
        return "unknown"
    try:
        path = urlsplit(raw.strip()).path or "/"
    except ValueError:
        return "unknown"
    return _clean(path)


def _disposition(report: dict) -> str:
    raw = report.get("disposition")
    return raw if raw in ("enforce", "report") else "report"


def extract_violations(payload) -> list:
    """The bodies of the CSP reports in ``payload``, in either format."""
    if isinstance(payload, dict) and isinstance(payload.get("csp-report"), dict):
        return [payload["csp-report"]]
    if isinstance(payload, list):
        return [
            item["body"]
            for item in payload[:MAX_REPORTS_PER_BODY]
            if isinstance(item, dict)
            and item.get("type") == "csp-violation"
            and isinstance(item.get("body"), dict)
        ]
    return []


def summarise(report: dict) -> tuple:
    """(disposition, directive, blocked, page): all that is ever logged."""
    return (_disposition(report), _directive(report), _blocked(report), _page(report))


class _LogBudget:
    """Log each distinct violation once per window, and at most N lines per
    window in all."""

    def __init__(self, window: float = REPEAT_WINDOW, budget: int = LOG_BUDGET, clock=time.monotonic):
        self.window = window
        self.budget = budget
        self._clock = clock
        self._lock = threading.Lock()
        self._seen: "OrderedDict[tuple, float]" = OrderedDict()
        self._window_start = clock()
        self._spent = 0
        self._announced = False

    def admit(self, key: tuple) -> Optional[str]:
        """``"log"``, ``"exhausted"`` (log that the budget ran out) or None."""
        now = self._clock()
        with self._lock:
            if now - self._window_start >= self.window:
                self._window_start, self._spent, self._announced = now, 0, False
            last = self._seen.get(key)
            if last is not None and now - last < self.window:
                return None
            if self._spent >= self.budget:
                if self._announced:
                    return None
                self._announced = True
                return "exhausted"
            self._spent += 1
            self._seen[key] = now
            self._seen.move_to_end(key)
            while len(self._seen) > _MAX_REMEMBERED:
                self._seen.popitem(last=False)
            return "log"

    def reset(self) -> None:
        with self._lock:
            self._seen.clear()
            self._window_start, self._spent, self._announced = self._clock(), 0, False


log_budget = _LogBudget()


def log_violations(reports: Iterable[dict]) -> int:
    """Log what the budget admits; returns how many lines were written."""
    written = 0
    for report in reports:
        key = summarise(report)
        verdict = log_budget.admit(key)
        if verdict == "log":
            disposition, directive, blocked, page = key
            logger.warning(
                "CSP violation (%s): directive=%s blocked=%s page=%s",
                disposition,
                directive,
                blocked,
                page,
            )
            written += 1
        elif verdict == "exhausted":
            logger.warning(
                "CSP violation reports: log budget of %d lines per hour spent; "
                "further new violations are not logged until it resets",
                log_budget.budget,
            )
            written += 1
    return written


async def _read_capped(request: Request) -> Optional[bytes]:
    """The body, or None when it is larger than MAX_REPORT_BYTES."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_REPORT_BYTES:
        return None
    chunks = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_REPORT_BYTES:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


@router.post(CSP_REPORT_PATH, status_code=204, include_in_schema=False)
@limiter.limit(RATE_LIMIT)
async def csp_report(request: Request) -> Response:
    body = await _read_capped(request)
    if body:
        try:
            payload = json.loads(body)
        except ValueError:
            payload = None
        log_violations(extract_violations(payload))
    return Response(status_code=204)
