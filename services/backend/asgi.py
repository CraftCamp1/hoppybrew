"""Single-container entrypoint: the API plus the built SPA on one port (#377).

HoppyBrew used to ship as two web containers - a Node/Nitro server that served
the generated SPA and proxied ``/api/**`` to FastAPI. The Nuxt app is
``ssr: false``, so that Node process only served static files and forwarded
requests. This module removes it: one image, one port, one origin.

``uvicorn asgi:app`` wraps the FastAPI app (``main:app``) in a small ASGI router:

* ``/api/**``, ``/health`` and the docs paths go to FastAPI, unchanged. An
  unknown ``/api/...`` path therefore still returns FastAPI's JSON 404, never
  the SPA shell.
* everything else is served from the generated SPA directory: the file when it
  exists, otherwise ``index.html``, so client-side routes like ``/batches/12``
  survive a deep link and a browser refresh.
* with no SPA directory present (plain backend development, and the whole test
  suite) every request goes to FastAPI, so ``main:app`` and ``asgi:app`` behave
  identically apart from the static files.

Why the SPA is *not* served by FastAPI routes:

1. (Historical, gone since #378.) ``main.py`` used to mount the API router
   twice - under ``/api`` and at the root - so the FastAPI app itself answered
   ``/recipes``, ``/batches``, ``/settings``, ``/suppliers`` and
   ``/references``, which are also the SPA's page routes. The API now lives
   under ``/api`` only, so that collision no longer exists; the two reasons
   below are what still keeps the assets out of FastAPI.
2. ``enforce_authentication`` only lets a short allowlist through without a
   token, so every JavaScript chunk would 401. The app shell is public today
   (Cloudflare Access is the perimeter), and it has to stay public or nobody can
   reach the login page.
3. ``SlowAPIMiddleware`` applies the global default limit (300/minute) to every
   request. One page load is dozens of asset requests, so a few reloads would
   rate-limit the user out of their own app.

Serving the assets in front of the FastAPI app avoids both.

Text assets leave gzip-compressed for a client that accepts it (#380): the
build is about 4 MB of JavaScript and CSS, and it compresses to roughly a
third. Only the SPA branch is compressed, and only for a whole-file ``GET`` of
a text format; the API's responses pass through exactly as before.
"""

import os
from pathlib import Path, PurePosixPath
from typing import Optional

from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware
from starlette.responses import FileResponse, PlainTextResponse, RedirectResponse
from starlette.staticfiles import StaticFiles

from logger_config import get_logger
from main import app as api_app
from utils.security_headers import SecurityHeadersMiddleware, inline_script_hashes

logger = get_logger("asgi")

# Path prefixes that belong to the API. Everything else is the SPA's.
# ``/health`` is the container healthcheck and the probe the reverse proxy uses;
# the docs paths are already disabled in production by main._docs_config, where
# FastAPI answers them with its own 404.
API_PREFIXES = ("/api/", "/docs/", "/redoc/")
API_PATHS = frozenset({"/api", "/health", "/openapi.json", "/docs", "/redoc"})

# Routes the Nitro server used to redirect (nuxt.config.ts routeRules, #243).
# A static build has no server to honour them, so they are kept here: old
# bookmarks must not land on a blank page.
REDIRECTS = {
    "/styles": "/beer-styles",
    "/createRecipe": "/recipes/newRecipe",
}

# Cache policy, mirroring the Nitro route rules the SPA shipped with: build
# assets are content-hashed and immutable, everything else must revalidate so a
# new deploy is picked up on the next navigation.
_IMMUTABLE = "public, max-age=31536000, immutable"
_REVALIDATE = "no-cache"

# Compression (#380). The formats below are the text a Nuxt build emits; images
# and fonts (png, jpg, webp, woff2, ico) are compressed already, and running
# them through gzip again spends CPU to save nothing. A response under 1 kB is
# left alone: it fits in one packet either way. Level 6 is zlib's own default
# rather than Starlette's 9: on the largest chunk (579 kB) it gives 210.4 kB in
# about 14 ms where level 9 gives 210.1 kB in about 18 ms, and this runs per
# request on a small box. The hashed assets are cached as immutable, so each
# one is compressed for a browser once per deploy rather than once per page
# view.
_COMPRESSIBLE_SUFFIXES = frozenset(
    {".js", ".mjs", ".css", ".html", ".json", ".map", ".svg", ".txt", ".xml", ".webmanifest"}
)
_GZIP_MINIMUM_SIZE = 1024
_GZIP_LEVEL = 6


def spa_directory() -> Optional[Path]:
    """The generated SPA directory, or None when this build has no SPA.

    The image copies ``nuxt generate``'s ``.output/public`` next to the backend
    code; HOPPYBREW_STATIC_DIR overrides that. A directory without an
    ``index.html`` is treated as absent - a half-copied image should fall back
    to a working API rather than serve 404s that look like routing bugs.
    """
    configured = os.getenv("HOPPYBREW_STATIC_DIR")
    candidate = Path(configured) if configured else Path(__file__).resolve().parent / "static"
    if (candidate / "index.html").is_file():
        return candidate
    return None


def is_api_path(path: str) -> bool:
    """True when the request belongs to the API rather than to the SPA."""
    return path in API_PATHS or path.startswith(API_PREFIXES)


def wants_app_shell(scope: dict) -> bool:
    """True when a miss should fall back to index.html rather than 404.

    A client-side route (``/batches/12``) is a navigation: GET/HEAD for a path
    whose last segment carries no file extension. A request for a missing
    *file* (``/_nuxt/stale.js``, ``/favicon.ico``, a source map) keeps its 404 -
    returning HTML there turns a cache-busting miss into a confusing parse
    error, and it is how a stale service worker reports itself honestly.
    """
    if scope.get("method") not in ("GET", "HEAD"):
        return False
    return "." not in scope["path"].rsplit("/", 1)[-1]


def cache_control_for(path: str) -> str:
    return _IMMUTABLE if path.startswith("/_nuxt/") else _REVALIDATE


def is_compressible_path(path: str) -> bool:
    """True when the SPA's answer for this path is text worth compressing.

    A path with no file extension is a client-side route, and its answer is the
    app shell (HTML); otherwise the extension decides.
    """
    name = path.rsplit("/", 1)[-1]
    if "." not in name:
        return True
    return PurePosixPath(name).suffix.lower() in _COMPRESSIBLE_SUFFIXES


def may_compress(scope: dict) -> bool:
    """True when this request may be answered with a gzip body.

    Only a ``GET`` for the whole file. A ``Range`` request is answered from the
    file as it is on disk: its offsets are offsets into the uncompressed bytes,
    and compressing the slice would hand the client something its
    ``Content-Range`` no longer describes. Whether the client accepts gzip at
    all is ``GZipMiddleware``'s decision, from ``Accept-Encoding``.
    """
    if scope.get("method") != "GET":
        return False
    return "range" not in Headers(scope=scope)


def _with_encoding_headers(send):
    """Wrap ``send`` so a compressible response is honest about its variants.

    ``Vary: Accept-Encoding`` goes on every answer for a compressible path -
    compressed or not, ``HEAD`` and ranges included - so a cache in front never
    hands the gzip body to a client that did not ask for one.

    A compressed answer also has its ``ETag`` made weak. ``StaticFiles`` derives
    the tag from the file on disk, so without this the gzip and the plain
    variant would share one strong validator, and a later ``If-Range`` could
    splice plain bytes onto a gzip body. A weak tag still revalidates
    (``If-None-Match`` gets its 304) but never satisfies ``If-Range``.
    """

    async def wrapped(message):
        if message["type"] == "http.response.start":
            headers = MutableHeaders(scope=message)
            # GZipMiddleware adds it too when it had a body to consider, and
            # ``add_vary_header`` appends without looking.
            if "accept-encoding" not in headers.get("vary", "").lower():
                headers.add_vary_header("Accept-Encoding")
            etag = headers.get("etag")
            if "content-encoding" in headers and etag and not etag.startswith("W/"):
                headers["etag"] = f"W/{etag}"
        await send(message)

    return wrapped


def _with_cache_control(send, value: str):
    """Wrap ``send`` so the outgoing response carries a Cache-Control header."""

    async def wrapped(message):
        if message["type"] == "http.response.start":
            MutableHeaders(scope=message)["cache-control"] = value
        await send(message)

    return wrapped


class SinglePortApp:
    """ASGI app: the FastAPI API plus the generated SPA on one port."""

    def __init__(self, api, spa_dir: Optional[Path]):
        self.api = api
        self.spa_dir = spa_dir
        self.assets = StaticFiles(directory=str(spa_dir)) if spa_dir else None
        self.index = spa_dir / "index.html" if spa_dir else None
        # The SPA branch behind gzip (#380). It skips a response that already
        # has a Content-Encoding and one below the minimum size on its own.
        self.spa_gzip = GZipMiddleware(
            self._spa, minimum_size=_GZIP_MINIMUM_SIZE, compresslevel=_GZIP_LEVEL
        )

    async def __call__(self, scope, receive, send):
        # Lifespan (database init, seeds), websockets and anything else that is
        # not a plain HTTP request belong to the application proper.
        if scope["type"] != "http" or self.assets is None:
            await self.api(scope, receive, send)
            return

        path = scope["path"]
        if is_api_path(path):
            await self.api(scope, receive, send)
            return

        target = REDIRECTS.get(path.rstrip("/") or "/")
        if target:
            await RedirectResponse(target, status_code=302)(scope, receive, send)
            return

        if is_compressible_path(path):
            send = _with_encoding_headers(send)
            if may_compress(scope):
                await self.spa_gzip(scope, receive, send)
                return
        await self._spa(scope, receive, send)

    async def _spa(self, scope, receive, send):
        """The SPA itself: the file when there is one, else the app shell."""
        path = scope["path"]
        if path == "/":
            await self._app_shell(scope, receive, send)
            return

        try:
            await self.assets(scope, receive, _with_cache_control(send, cache_control_for(path)))
        except StarletteHTTPException as exc:
            # StaticFiles raises before sending anything, so it is still safe to
            # answer here. 404 is the only status it raises for a plain GET.
            if exc.status_code == 404 and wants_app_shell(scope):
                await self._app_shell(scope, receive, send)
            else:
                # exc.detail carries the right wording per status ("Not Found",
                # "Method Not Allowed" for a write to the static layer).
                await PlainTextResponse(exc.detail, status_code=exc.status_code)(scope, receive, send)

    async def _app_shell(self, scope, receive, send):
        response = FileResponse(self.index, headers={"cache-control": _REVALIDATE})
        await response(scope, receive, send)


_spa_dir = spa_directory()
if _spa_dir:
    logger.info("Serving the SPA from %s alongside the API", _spa_dir)
else:
    logger.info("No SPA directory found; serving the API only")

# Security headers and the Content-Security-Policy on every response, SPA and
# API alike (#574). Outermost, so nothing answers without them; the policy
# allows the SPA's inline scripts by hash, read from this build's HTML.
app = SecurityHeadersMiddleware(
    SinglePortApp(api_app, _spa_dir),
    script_hashes=inline_script_hashes(_spa_dir),
)
