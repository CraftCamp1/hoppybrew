"""Security headers on every response, from the app itself (#574).

Production serves the app through Cloudflare -> cloudflared -> Traefik, and
none of those add security headers (Cloudflare adds a 300 s HSTS and nothing
else). The repo's nginx example config set some, but nothing serves through it.
So the app sets them, on every answer -- the SPA's HTML and assets, the API's
JSON, redirects, 404s -- whatever sits in front of it:

``X-Content-Type-Options: nosniff``
    A JSON body or an uploaded attachment is never re-sniffed into HTML.
``X-Frame-Options: DENY`` (+ CSP ``frame-ancestors 'none'``)
    Nobody frames HoppyBrew. The CSP directive is the modern spelling; XFO is
    what still binds while the CSP is report-only.
``Referrer-Policy: strict-origin-when-cross-origin``
    Other sites see the origin only, never a path. Not ``no-referrer``: a
    YouTube embed (the video library, #560/#571) refuses to play without one.
``Permissions-Policy``
    Powerful features the app never uses are switched off for the page and any
    frame in it. The app opens no camera itself: "Take a photo" in the Tasting
    Journal is a file input, which hands over to the phone's camera app and is
    not covered by this policy. No microphone, no location. Left alone,
    because the YouTube player asks for them: autoplay, fullscreen,
    picture-in-picture, encrypted-media, accelerometer, gyroscope,
    clipboard-write, web-share.
``Strict-Transport-Security``
    Only on a request that arrived over HTTPS (``utils.client_ip.forwarded_https``:
    the proxy headers count only from a trusted proxy), ``max-age`` from
    ``HSTS_MAX_AGE`` (a year), no ``includeSubDomains``, no ``preload``.
``Content-Security-Policy[-Report-Only]``
    See ``build_csp`` and ``CSP_MODE``. Violations are posted to
    ``/api/csp-report`` (api/endpoints/csp_report.py), which logs them.

    ``report-uri`` only, no ``report-to``. Checked in Chromium (#574): a
    ``report-uri`` report is posted at once, same-origin, *with the page's
    cookies*, so it passes Cloudflare Access like any other request. With a
    ``report-to`` directive present Chromium stops using ``report-uri`` and
    queues the report for the Reporting API instead, which ignores the
    ``Reporting-Endpoints`` header on plain HTTP and never delivered a report
    in the throwaway test. The endpoint already accepts the Reporting API's
    format, so ``report-to`` can be added once it is seen to work behind
    Access.

A header the response already carries is left alone, so an endpoint that needs
a different value for itself can still set one.

This wraps the whole single-port app in ``asgi.py`` (the SPA and the API), not
the FastAPI app in ``main.py``: that is the one place every response passes
through, and it is where the SPA's inline scripts are known (``script_hashes``).
"""

from __future__ import annotations

import base64
import hashlib
import re
from pathlib import Path
from typing import Iterable, Optional, Sequence

from starlette.datastructures import Headers, MutableHeaders

from config import settings
from logger_config import get_logger
from utils.client_ip import forwarded_https

logger = get_logger(__name__)

#: Where browsers post violation reports. Registered by api/endpoints/csp_report.py.
CSP_REPORT_URI = "/api/csp-report"

CSP_MODES = ("report-only", "enforce", "off")

PERMISSIONS_POLICY = ", ".join(
    f"{feature}=()"
    for feature in (
        "camera",
        "microphone",
        "geolocation",
        "payment",
        "usb",
        "serial",
        "hid",
        "midi",
        "magnetometer",
        "display-capture",
    )
)

# Third-party origins the browser talks to, and why. Everything else is 'self'.
#
# * www.youtube.com: the IFrame Player API script (`/iframe_api`) and the
#   widget script it loads from `/s/player/...` (the video library, #560).
# * www.youtube-nocookie.com: the player frame itself (privacy-enhanced host).
# * img-src https: recipe photos are any image URL a brewer pastes, supplier
#   product images come from whatever shop was scraped, and the video
#   thumbnails are on i.ytimg.com. data: is a recipe photo uploaded from the
#   device (stored as a data URL) and the small SVGs in the stylesheet. blob:
#   is a Tasting Journal photo that is still only on this phone; a blob: URL is
#   made by the page itself, so it lets nothing in from outside.
# * api.exchangerate-api.com: composables/useCurrency.ts fetches exchange
#   rates from the browser.
#
# style-src needs 'unsafe-inline'. Measured with a browser sweep of every page
# under `style-src 'self'` (#574): 160 style-src-elem violations, all from two
# libraries that insert <style> elements at run time -- @nuxt/icon (one per
# icon, contents vary) and VueUse's useColorMode (a transition-off rule while
# the theme switches). Their text is not fixed, so hashes cannot cover them,
# and a static build has no per-response nonce to hand them. Inline *style*
# can restyle the page but cannot run code; script-src has no 'unsafe-inline'
# and no 'unsafe-eval'.
YOUTUBE_SCRIPT = "https://www.youtube.com"
YOUTUBE_FRAME = "https://www.youtube-nocookie.com"
EXCHANGE_RATES = "https://api.exchangerate-api.com"


# Nuxt's built-in 404 page (nuxt/dist/app/components/error-404.vue, Nuxt 4.7)
# adds this inline script through useHead: it swaps "Back home" for "Go back"
# when there is history to go back to. It lives in the JS bundle, not in any
# HTML file, so it is allowed by the hash of its text. If a Nuxt upgrade
# changes it, the log shows `directive=script-src-elem blocked=inline` on a 404
# page; enforced, the only effect is "Back home" instead of "Go back" there.
NUXT_404_SCRIPT = (
    "(()=>{if(!(window.history.state&&window.history.state.back||"
    'document.referrer.startsWith(window.location.origin+"/")))return;'
    'const t=document.querySelector("[data-back-home]"),'
    'e=document.querySelector("[data-back-previous]");'
    "t&&e&&(e.onclick=()=>window.history.back(),t.hidden=!0,e.hidden=!1)})();"
)


def sha256_source(text: str) -> str:
    """``'sha256-...'``: the CSP hash source for this inline script text."""
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    return "'sha256-" + base64.b64encode(digest).decode("ascii") + "'"


def build_csp(script_hashes: Sequence[str] = ()) -> str:
    """The policy. ``script_hashes`` are ``'sha256-...'`` sources for the
    SPA's inline scripts (see ``inline_script_hashes``)."""
    script_src = ["'self'", *script_hashes, sha256_source(NUXT_404_SCRIPT), YOUTUBE_SCRIPT]
    directives = [
        ("default-src", ["'self'"]),
        ("script-src", script_src),
        ("style-src", ["'self'", "'unsafe-inline'"]),
        ("img-src", ["'self'", "data:", "blob:", "https:"]),
        ("font-src", ["'self'"]),
        ("connect-src", ["'self'", EXCHANGE_RATES]),
        ("frame-src", [YOUTUBE_FRAME]),
        ("worker-src", ["'self'"]),
        ("manifest-src", ["'self'"]),
        ("media-src", ["'self'"]),
        ("object-src", ["'none'"]),
        ("base-uri", ["'none'"]),
        ("form-action", ["'self'"]),
        ("frame-ancestors", ["'none'"]),
        ("report-uri", [CSP_REPORT_URI]),
    ]
    return "; ".join(f"{name} {' '.join(values)}" for name, values in directives)


# ---------------------------------------------------------------------------
# The SPA's inline scripts
# ---------------------------------------------------------------------------
# `nuxt generate` writes two executable inline scripts into every HTML file:
# the import map (`<script type="importmap">`) and the runtime config
# (`<script>window.__NUXT__={}; ... buildId ...</script>`). Their text changes
# with every build (the build id, the git sha, the chunk hashes), so the hashes
# cannot be written down here; they are read from the build when the app
# starts. The `<script type="application/json">` payload is data, not code, and
# CSP does not apply to it.

_SCRIPT_RE = re.compile(r"<script\b([^>]*)>(.*?)</script\s*>", re.IGNORECASE | re.DOTALL)
_TYPE_RE = re.compile(r"""\btype\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", re.IGNORECASE)
_SRC_RE = re.compile(r"\bsrc\s*=", re.IGNORECASE)
_EXECUTABLE_TYPES = frozenset(
    {
        "",
        "module",
        "importmap",
        "text/javascript",
        "application/javascript",
        "application/ecmascript",
        "text/ecmascript",
    }
)
_MAX_HTML_FILES = 500
_MAX_HTML_BYTES = 2 * 1024 * 1024


def _is_executable(attributes: str) -> bool:
    if _SRC_RE.search(attributes):
        return False
    match = _TYPE_RE.search(attributes)
    script_type = next((g for g in match.groups() if g is not None), "") if match else ""
    return script_type.strip().lower() in _EXECUTABLE_TYPES


def hashes_in_html(html: str) -> list:
    """``'sha256-...'`` for each executable inline script in ``html``."""
    found = []
    for match in _SCRIPT_RE.finditer(html):
        attributes, body = match.group(1), match.group(2)
        if not body or not _is_executable(attributes):
            continue
        found.append(sha256_source(body))
    return found


def inline_script_hashes(spa_dir: Optional[Path]) -> tuple:
    """Hashes of every executable inline script in the generated SPA.

    All HTML files, not just index.html: the prerendered route shells
    (``/login/index.html``, ``200.html``, ``404.html``) are served too. In
    practice they all carry the same two scripts.
    """
    if spa_dir is None:
        return ()
    hashes: list = []
    files = sorted(Path(spa_dir).rglob("*.html"))[:_MAX_HTML_FILES]
    for path in files:
        try:
            if path.stat().st_size > _MAX_HTML_BYTES:
                continue
            html = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            logger.warning("Could not read %s for its inline scripts", path)
            continue
        for value in hashes_in_html(html):
            if value not in hashes:
                hashes.append(value)
    return tuple(hashes)


# ---------------------------------------------------------------------------
# The middleware
# ---------------------------------------------------------------------------


def _csp_mode(raw: Optional[str]) -> str:
    mode = (raw or "report-only").strip().lower()
    if mode not in CSP_MODES:
        logger.error(
            "CSP_MODE=%r is not one of %s; using report-only", raw, ", ".join(CSP_MODES)
        )
        return "report-only"
    return mode


class SecurityHeadersMiddleware:
    """Pure ASGI middleware: adds the headers to every HTTP response."""

    def __init__(
        self,
        app,
        *,
        script_hashes: Iterable[str] = (),
        csp_mode: Optional[str] = None,
        hsts_max_age: Optional[int] = None,
    ):
        self.app = app
        self.csp_mode = _csp_mode(settings.CSP_MODE if csp_mode is None else csp_mode)
        self.hsts_max_age = settings.HSTS_MAX_AGE if hsts_max_age is None else hsts_max_age
        self.csp = build_csp(tuple(script_hashes))

        headers = [
            ("x-content-type-options", "nosniff"),
            ("x-frame-options", "DENY"),
            ("referrer-policy", "strict-origin-when-cross-origin"),
            ("permissions-policy", PERMISSIONS_POLICY),
        ]
        if self.csp_mode != "off":
            name = (
                "content-security-policy"
                if self.csp_mode == "enforce"
                else "content-security-policy-report-only"
            )
            headers.append((name, self.csp))
        self.headers = tuple(headers)
        self.hsts = f"max-age={self.hsts_max_age}" if self.hsts_max_age > 0 else None

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        hsts = None
        if self.hsts:
            client = scope.get("client")
            peer = client[0] if client else None
            if forwarded_https(peer, scope.get("scheme", "http"), Headers(scope=scope)):
                hsts = self.hsts

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in self.headers:
                    if name not in headers:
                        headers[name] = value
                if hsts and "strict-transport-security" not in headers:
                    headers["strict-transport-security"] = hsts
            await send(message)

        await self.app(scope, receive, send_with_headers)
