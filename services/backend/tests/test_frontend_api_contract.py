"""Contract test: every API URL the frontend hard-codes must be a real backend route.

Why this exists
---------------
GitHub #366/#367: three pages called URLs that no longer existed (or never did),
so the browser got a silent 404 and the page showed zeros or "failed to import".
Nothing in CI noticed, because the frontend's URLs are plain strings and the
backend's routes live in another language.

This test closes that gap. It reads the route table out of the running FastAPI
app (``app.openapi()``) rather than a checked-in copy of ``openapi.json``, so it
cannot drift away from the real routes, and it statically scans the Nuxt sources
for the API URL literals they pass to ``fetch`` / ``buildUrl`` / ``$fetch``.
Every literal it can resolve has to match a route.

Scope and limits
----------------
A static scan only sees URLs that are written down. A call site that builds its
path from a variable (``buildUrl(path)``) is skipped on purpose - see
``_UNRESOLVED``. That is the honest trade-off: this test proves the URLs we can
read are real, not that every request the app can make is.

``_KNOWN_MISMATCHES`` is the list of call sites that are still wrong and have a
GitHub issue. The assertion is on equality, not containment, so a *new* bad URL
fails the test, and fixing a listed one also fails until the entry is removed.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterator, NamedTuple

import pytest
from fastapi.routing import APIRoute

from main import app


# --------------------------------------------------------------------------- #
# Where to look
# --------------------------------------------------------------------------- #

# tests/ -> backend/ -> services/ -> repo root
_REPO_ROOT = Path(__file__).resolve().parents[3]
_FRONTEND = _REPO_ROOT / "services" / "nuxt3-shadcn"

# Hand-written frontend source. Generated output (.nuxt, .output), dependencies
# and the test suites themselves are excluded: a mock URL in a unit test is not
# a call the app makes.
_SCAN_DIRS = (
    "pages",
    "components",
    "composables",
    "layouts",
    "middleware",
    "plugins",
    "utils",
    "stores",
)
_SCAN_SUFFIXES = (".vue", ".ts", ".js")

# In a .vue file only the <script> block makes requests. The <template> is
# excluded because an API-shaped string there is almost always text shown to the
# user - e.g. settings.vue has `placeholder="/api/devices/ispindel/data"`, which
# tells the user what to type into their device, not a URL the app calls.
_SCRIPT_BLOCK_RE = re.compile(
    r"<script\b[^>]*>(?P<body>.*?)</script\s*>", re.DOTALL | re.IGNORECASE
)
_EXCLUDE_PARTS = {
    "node_modules",
    ".nuxt",
    ".output",
    "dist",
    "tests",
    "__tests__",
    "test",
}

# Paths that are not backend API routes and must not be checked against it:
# the Nuxt proxy catch-all, static assets, and the docs/schema endpoints that
# FastAPI serves outside the OpenAPI "paths" table.
_NOT_API_ROUTES = {
    "/api",
    "/api/",
    "/docs",
    "/redoc",
    "/openapi.json",
}

# Call sites whose URL is assembled from a variable, so a static scan cannot
# resolve it. Listed by the literal we see, for the record.
_UNRESOLVED = "<dynamic>"


class ApiCall(NamedTuple):
    """One API URL literal found in the frontend sources."""

    file: str  # repo-relative, for a readable failure message
    line: int
    raw: str  # exactly what the source says
    path: str  # normalised, ready to match against the route table


# --------------------------------------------------------------------------- #
# Known-bad URLs that still need fixing (each with its issue)
# --------------------------------------------------------------------------- #
#
# Keep this empty if you can. An entry here means a page is calling a route
# that does not exist, i.e. a user-visible bug that is merely *tracked*.
_KNOWN_MISMATCHES: dict[str, str] = {
    # Empty, and worth keeping that way (#375, T11). The three entries that
    # lived here were the "Clone recipe" POST and two calls in a dead user
    # dialog; the clone endpoint exists now and the dialog is deleted.
}


# --------------------------------------------------------------------------- #
# The backend route table
# --------------------------------------------------------------------------- #

def _backend_route_patterns() -> set[tuple[str, ...]]:
    """Every backend route as a tuple of segments, ``{param}`` as a wildcard.

    Generated from the live app. The API router is mounted under ``/api``
    only (#378; see ``main.py``), and that prefix is stripped here because the
    frontend's ``buildUrl`` strips it too. With the second, root mount gone
    this comparison is exact: it is what caught ``/api/logs`` and
    ``/api/library/...``, two URLs that had only ever resolved through it.
    """
    patterns: set[tuple[str, ...]] = set()
    for raw_path in app.openapi()["paths"]:
        patterns.add(_segments(_strip_api_prefix(raw_path)))
    # Routes left out of the schema (``include_in_schema=False``) are real
    # routes too: ``/api/reauth`` is one, and the "Sign in again" link calls it.
    for route in app.routes:
        if isinstance(route, APIRoute) and not route.include_in_schema:
            patterns.add(_segments(_strip_api_prefix(route.path)))
    return patterns


def _strip_api_prefix(path: str) -> str:
    """Drop one leading ``/api`` segment, mirroring ``useApiConfig.normalizePath``."""
    stripped = re.sub(r"^/api(?=/|$)", "", path)
    return stripped or "/"


def _segments(path: str) -> tuple[str, ...]:
    """Split a path into comparable segments; ``{param}`` becomes a wildcard."""
    out = []
    for segment in path.strip("/").split("/"):
        if not segment:
            continue
        out.append("*" if segment.startswith("{") and segment.endswith("}") else segment)
    return tuple(out)


# --------------------------------------------------------------------------- #
# Scanning the frontend
# --------------------------------------------------------------------------- #

# fetch('/x'), $fetch("/x"), useFetch(`/x`), buildUrl('/x'), apiFetch('/x'), ...
_CALL_RE = re.compile(
    r"""(?:buildUrl|fetch|\$fetch|useFetch|useLazyFetch|apiFetch|get|post|put|patch|del|delete)
        \s*\(\s*
        (['"`])(?P<url>[^'"`]*)\1""",
    re.VERBOSE,
)

# A bare '/api/...' string literal anywhere, so a call shape the regex above
# does not know about still gets checked.
_BARE_API_RE = re.compile(r"""(['"`])(?P<url>/api/[^'"`\s]*)\1""")

# A request function handed a root-absolute path *directly*, i.e. not wrapped
# in buildUrl(). Written to match only when a quote follows the opening paren,
# so `$fetch(buildUrl('/x'))` -- where the next token is an identifier -- does
# not match. See test_requests_go_through_buildUrl for why this matters.
_UNWRAPPED_FETCH_RE = re.compile(
    r"""(?P<fn>\$fetch|useLazyFetch|useFetch|fetch)
        \s*\(\s*
        (['"`])(?P<url>/[^'"`]*)\2""",
    re.VERBOSE,
)

# Request helpers that apply buildUrl themselves, so passing them a bare path
# is correct. `apiFetch` is useApiFetch's wrapper; buildUrl is the thing itself.
_URL_BUILDING_HELPERS = ("buildUrl", "apiFetch")


def _frontend_files() -> Iterator[Path]:
    for directory in _SCAN_DIRS:
        root = _FRONTEND / directory
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*")):
            if path.suffix not in _SCAN_SUFFIXES:
                continue
            if _EXCLUDE_PARTS & set(path.parts):
                continue
            if ".test." in path.name or ".spec." in path.name:
                continue
            yield path


def _searchable_text(path: Path, text: str) -> str:
    """The part of a source file that can actually issue a request.

    For a .vue file that is the <script> block(s); for .ts/.js the whole file.
    Comments are blanked either way, so the worked examples in
    ``useApiConfig.ts``'s docblock are not mistaken for call sites.

    Line numbers are preserved throughout (removed regions keep their
    newlines), so failures point at the real line.
    """
    if path.suffix == ".vue":
        # Blank the whole file, then restore only the script bodies.
        chars = [c if c == "\n" else " " for c in text]
        for match in _SCRIPT_BLOCK_RE.finditer(text):
            start, end = match.span("body")
            chars[start:end] = list(text[start:end])
        text = "".join(chars)
    return _strip_comments(text)


def _strip_comments(text: str) -> str:
    """Blank out // and /* */ comments, keeping every newline in place.

    Quoted strings (including template literals) are left alone, so a `//`
    inside a URL is not treated as the start of a comment.
    """
    out: list[str] = []
    i, n = 0, len(text)
    quote: str | None = None
    while i < n:
        char = text[i]
        if quote is not None:
            out.append(char)
            if char == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if char == quote:
                quote = None
            i += 1
            continue
        if char in "'\"`":
            quote = char
            out.append(char)
            i += 1
            continue
        if char == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
            continue
        if char == "/" and i + 1 < n and text[i + 1] == "*":
            end = text.find("*/", i + 2)
            end = n if end == -1 else end + 2
            out.append("".join("\n" if c == "\n" else " " for c in text[i:end]))
            i = end
            continue
        out.append(char)
        i += 1
    return "".join(out)


def _normalise(url: str) -> str | None:
    """Turn a source literal into a comparable path, or None if not checkable.

    Returns ``_UNRESOLVED`` for a path whose *first* segment is interpolated,
    since then we cannot tell which route it is at all.
    """
    # Absolute URLs point at something other than our API (CDNs, external docs).
    if re.match(r"^[a-z][a-z0-9+.-]*://", url, re.IGNORECASE):
        return None
    # Drop query string and fragment.
    url = url.split("?", 1)[0].split("#", 1)[0]
    if not url.startswith("/"):
        return None
    # `${...}` interpolations are path params.
    url = re.sub(r"\$\{[^}]*\}", "*", url)
    normalised = _strip_api_prefix(url)
    # If the first segment is itself interpolated we cannot tell which route
    # this is (e.g. useInventoryLedger's `buildUrl(`/api${endpoint}`)` helper -
    # its own call sites are scanned separately via `apiFetch(...)`).
    first = normalised.strip("/").split("/", 1)[0]
    if "*" in first:
        return _UNRESOLVED
    return normalised


def _collect_calls() -> list[ApiCall]:
    calls: list[ApiCall] = []
    seen: set[tuple[str, int, str]] = set()
    for file in _frontend_files():
        rel = file.relative_to(_REPO_ROOT).as_posix()
        text = _searchable_text(file, file.read_text(encoding="utf-8", errors="replace"))
        for lineno, line in enumerate(text.splitlines(), start=1):
            for match in list(_CALL_RE.finditer(line)) + list(_BARE_API_RE.finditer(line)):
                raw = match.group("url")
                path = _normalise(raw)
                if path is None or path == _UNRESOLVED:
                    continue
                if raw in _NOT_API_ROUTES or path in _NOT_API_ROUTES:
                    continue
                key = (rel, lineno, raw)
                if key in seen:
                    continue
                seen.add(key)
                calls.append(ApiCall(file=rel, line=lineno, raw=raw, path=path))
    return calls


def _matches(path: str, patterns: set[tuple[str, ...]]) -> bool:
    """True if ``path`` matches a route; ``*`` is a wildcard on either side."""
    candidate = _segments(path)
    for pattern in patterns:
        if len(pattern) != len(candidate):
            continue
        if all(
            p == c or p == "*" or c == "*"
            for p, c in zip(pattern, candidate)
        ):
            return True
    return False


# --------------------------------------------------------------------------- #
# Tests
# --------------------------------------------------------------------------- #

def test_frontend_sources_are_present():
    """Guard: a silent empty scan would make the contract test meaningless."""
    assert _FRONTEND.is_dir(), f"frontend not found at {_FRONTEND}"
    files = list(_frontend_files())
    assert len(files) > 50, f"only {len(files)} frontend files scanned, expected the whole app"
    calls = _collect_calls()
    assert len(calls) > 100, f"only {len(calls)} API URLs found, the scanner is probably broken"


def test_route_table_is_generated_from_the_app():
    """Guard: the route table must come from the app, not an empty/stale source."""
    patterns = _backend_route_patterns()
    assert len(patterns) > 100, f"only {len(patterns)} backend routes, app not fully loaded"
    # A couple of routes that must exist, to catch a wholesale naming change.
    assert _segments("/recipes") in patterns
    assert _segments("/batches") in patterns


def test_every_frontend_api_url_matches_a_backend_route():
    """The contract: no page may call a URL the backend does not serve."""
    patterns = _backend_route_patterns()
    mismatches = [call for call in _collect_calls() if not _matches(call.path, patterns)]

    unexpected = [c for c in mismatches if f"{c.file}:{c.line}" not in _KNOWN_MISMATCHES]
    fixed = sorted(
        set(_KNOWN_MISMATCHES) - {f"{c.file}:{c.line}" for c in mismatches}
    )

    report = []
    if unexpected:
        report.append(
            "These frontend URLs do not match any backend route "
            "(the browser gets a 404):"
        )
        report += [f"  {c.file}:{c.line}  {c.raw}  ->  {c.path}" for c in unexpected]
    if fixed:
        report.append(
            "These entries in _KNOWN_MISMATCHES now match a real route. "
            "Remove them from the list:"
        )
        report += [f"  {site}  ({_KNOWN_MISMATCHES[site]})" for site in fixed]

    assert not report, "\n".join(report)


@pytest.mark.parametrize(
    ("path", "label"),
    [
        ("/recipes/import/beerxml", "BeerXML import (#366)"),
        ("/equipment-profiles", "profiles hub equipment count (#367, renamed #233)"),
        ("/supplier-products", "suppliers product count (#367)"),
    ],
)
def test_routes_the_fixed_pages_depend_on_exist(path, label):
    """Pin the three routes #366/#367 point the pages at.

    If one of these is ever renamed, this fails with the page it breaks named,
    instead of the page quietly going back to showing 0.
    """
    assert _matches(path, _backend_route_patterns()), f"{path} is gone, breaks {label}"


def _unwrapped_fetches() -> list[ApiCall]:
    """Request calls given a root-absolute path without ``buildUrl``."""
    found: list[ApiCall] = []
    for file in _frontend_files():
        rel = file.relative_to(_REPO_ROOT).as_posix()
        text = _searchable_text(file, file.read_text(encoding="utf-8", errors="replace"))
        for lineno, line in enumerate(text.splitlines(), start=1):
            for match in _UNWRAPPED_FETCH_RE.finditer(line):
                raw = match.group("url")
                # A same-origin asset or page path is not an API call.
                if raw in _NOT_API_ROUTES:
                    continue
                found.append(
                    ApiCall(file=rel, line=lineno, raw=raw, path=raw)
                )
    return found


def test_requests_go_through_buildUrl():
    """A root-absolute path must be built by ``buildUrl``, never passed raw.

    The route-table test above cannot see this class of bug, and #375 is the
    proof. ``cloneRecipe()`` did ``$fetch('/recipes/{id}/clone')``. That is
    **not** the API: ``asgi.py`` sends only ``/api/**``, ``/health`` and the
    docs paths to FastAPI and serves the SPA for everything else, so the
    browser got ``index.html`` back with a 200 and the page navigated to
    ``/recipes/undefined``.

    The route-table test did flag that call -- but only because
    ``/recipes/{id}/clone`` did not exist in the backend yet. The moment the
    endpoint was added, that check went green while the call was still going to
    the wrong origin. Matching a URL against the route table answers "does this
    route exist", not "will this request reach it"; this test is the second
    question.

    It lands with no exception list: of the 135 root-absolute request paths in
    the app, 128 already go through ``buildUrl`` and 6 through ``apiFetch``.
    The clone call was the only one that did not.
    """
    offenders = _unwrapped_fetches()

    report = [
        f"  {c.file}:{c.line}  {c.raw}"
        for c in offenders
    ]
    assert not report, "\n".join(
        [
            "These requests pass a root-absolute path straight to fetch, so they",
            f"go to the app's own origin and get the SPA shell, not the API."
            f" Wrap them in one of {_URL_BUILDING_HELPERS}:",
            *report,
        ]
    )


def test_the_buildUrl_scanner_can_see_an_unwrapped_call():
    """Guard: the regex above must not be silently matching nothing.

    A check whose only evidence is "it passes" is worth very little, so this
    runs it against the exact shape #375 had and against the fixed shape, and
    asserts it tells them apart.
    """
    broken = "const r = await $fetch(`/recipes/${id}/clone`, { method: 'POST' })"
    fixed = "const r = await $fetch(buildUrl(`/recipes/${id}/clone`), { method: 'POST' })"

    assert _UNWRAPPED_FETCH_RE.search(broken), "the scanner missed the #375 bug"
    assert not _UNWRAPPED_FETCH_RE.search(fixed), "the scanner flags a correct call"


def test_the_old_broken_urls_are_still_absent():
    """The URLs from #366/#367 never existed; make sure nobody 'restores' them.

    ``/equipment-profiles`` was the other one. It is the equipment router's
    real name since #233, and the pages call it, so it is no longer listed.
    """
    patterns = _backend_route_patterns()
    for path in ("/recipe/import",):
        assert not _matches(path, patterns), (
            f"{path} now exists in the backend; the frontend fix for #366/#367 "
            "assumed it does not - re-check which URL the pages should use"
        )
