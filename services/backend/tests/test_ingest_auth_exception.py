"""The device-ingest auth exception, and its blast radius.

``enforce_authentication`` in ``main.py`` rejects every request without a
decodable JWT unless its path is in ``_PUBLIC_AUTH_PATHS``. Device ingest adds
the first entry to that set that is neither a probe nor the login itself, so
these tests exist to pin exactly how far the loosening goes -- and to fail
loudly if somebody later widens it, whether on purpose or by adding a path to
the wrong place.

The rest of the suite cannot exercise this middleware at all: it short-circuits
on ``TESTING=1``, which conftest sets for every test. So the middleware function
is driven directly here, with ``TESTING`` removed and ``AUTH_ENABLED`` on, which
is the live configuration.
"""

import asyncio

import pytest
from starlette.requests import Request
from starlette.responses import JSONResponse

import config
import main
from api.endpoints.device_ingest import ISPINDEL_INGEST_PATH
from api.endpoints.reauth import REAUTH_PATH
from api.endpoints.csp_report import CSP_REPORT_PATH


# Every path the ingest feature is allowed to open, and nothing else. One
# spelling since #378: the API router is mounted under /api only, so the bare
# path is not a route and must not be on the allowlist either.
INGEST_PATHS = {f"/api{ISPINDEL_INGEST_PATH}"}

# Likewise for the Cloudflare Access re-authentication bounce (#433), which is
# public for a different reason: a top-level navigation has no Authorization
# header to send. See tests/test_endpoints/test_reauth.py for what the route
# itself will and will not do with its one parameter.
REAUTH_PATHS = {f"/api{REAUTH_PATH}"}

# CSP violation reports (#574): a browser posts them on its own, with no
# Authorization header. See tests/test_csp_report.py for what the route keeps.
CSP_REPORT_PATHS = {f"/api{CSP_REPORT_PATH}"}

ALWAYS_PUBLIC = {
    "/",
    "/health",
    "/api/health",
    "/api/auth/token",
    # Sign-out (#614): it only clears the session cookie, and it has to work
    # with an expired one. Guarded by the CSRF header instead; see
    # tests/test_auth_cookie.py.
    "/api/auth/logout",
} | INGEST_PATHS | REAUTH_PATHS | CSP_REPORT_PATHS

# App-level routes, so they have no /api spelling.
DOCS_PATHS = {
    "/docs",
    "/redoc",
    "/openapi.json",
}

# What the root mount of the API router used to answer and the allowlist used
# to open (#378). Neither is true any more.
FORMER_ROOT_SPELLINGS = {ISPINDEL_INGEST_PATH, REAUTH_PATH, "/auth/token"}


# --- the allowlist, by set equality ---------------------------------------


def test_the_production_allowlist_is_exactly_this():
    """Set equality, not ``in``: a future addition has to come through here."""
    assert main._build_public_auth_paths(True) == ALWAYS_PUBLIC


def test_the_development_allowlist_is_exactly_this_by_default():
    """2.1.0: the docs need a sign-in unless API_DOCS=public says otherwise."""
    assert main._build_public_auth_paths(False) == ALWAYS_PUBLIC
    assert main._build_public_auth_paths(False, "signed-in") == ALWAYS_PUBLIC
    assert main._build_public_auth_paths(False, "off") == ALWAYS_PUBLIC


def test_api_docs_public_adds_the_docs_and_nothing_else():
    assert main._build_public_auth_paths(False, "public") == ALWAYS_PUBLIC | DOCS_PATHS
    # Production wins over API_DOCS=public.
    assert main._build_public_auth_paths(True, "public") == ALWAYS_PUBLIC


def test_the_running_app_does_not_publish_its_docs(middleware_enforcing):
    """The default settings: /docs and /openapi.json answer 401 to a stranger."""
    assert config.settings.API_DOCS == "signed-in"
    for path in sorted(DOCS_PATHS):
        assert path not in main._PUBLIC_AUTH_PATHS
        assert _call_middleware(path, method="GET") == 401, path


def test_a_signed_in_browser_reads_the_docs(middleware_enforcing):
    """The session cookie the app's own sign-in set is enough to open /docs."""
    from auth import AUTH_COOKIE_NAME, create_access_token

    token = create_access_token({"sub": "admin"})
    for path in sorted(DOCS_PATHS):
        assert _call_middleware(
            path, method="GET", headers={"Cookie": f"{AUTH_COOKIE_NAME}={token}"}
        ) == "passed", path


def test_the_ingest_exception_is_one_path_and_no_more():
    """The feature's whole contribution to the public surface."""
    before = ALWAYS_PUBLIC - INGEST_PATHS
    assert main._build_public_auth_paths(True) - before == INGEST_PATHS
    assert len(INGEST_PATHS) == 1


def test_the_reauth_exception_is_one_path_and_no_more():
    """Same measurement for #433: exactly one path."""
    before = ALWAYS_PUBLIC - REAUTH_PATHS
    assert main._build_public_auth_paths(True) - before == REAUTH_PATHS
    assert len(REAUTH_PATHS) == 1


def test_the_csp_report_exception_is_one_path_and_no_more():
    """Same measurement for #574: exactly one path."""
    before = ALWAYS_PUBLIC - CSP_REPORT_PATHS
    assert main._build_public_auth_paths(True) - before == CSP_REPORT_PATHS
    assert len(CSP_REPORT_PATHS) == 1


def test_the_root_spellings_are_neither_routes_nor_public(middleware_enforcing):
    """#378: the bare paths went with the root mount, allowlist entry included.

    An allowlist entry for a path that is not a route opens nothing today, but
    it would open whatever is registered there tomorrow -- so the entry has to
    go with the route, not linger after it.
    """
    registered = {
        route.path for route in main.app.routes if hasattr(route, "path")
    }
    for production in (True, False):
        assert not FORMER_ROOT_SPELLINGS & main._build_public_auth_paths(production)
    for path in sorted(FORMER_ROOT_SPELLINGS):
        assert path not in registered, path
        assert _call_middleware(path) == 401, path


def test_the_allowlist_path_is_the_path_the_route_is_registered_at():
    """The allowlist string and the route cannot drift apart.

    Both come from ``ISPINDEL_INGEST_PATH``; this asserts the route really is
    mounted where the allowlist says, so the entry is not dead and not a typo
    that silently opens nothing while the real path stays shut.
    """
    registered = {
        route.path for route in main.app.routes if hasattr(route, "path")
    }
    assert INGEST_PATHS <= registered


def test_the_reauth_allowlist_paths_are_where_the_route_is_registered():
    """As above, for #433: the entry is not a typo opening nothing."""
    registered = {
        route.path for route in main.app.routes if hasattr(route, "path")
    }
    assert REAUTH_PATHS <= registered


def test_the_csp_report_allowlist_path_is_where_the_route_is_registered():
    registered = {
        route.path for route in main.app.routes if hasattr(route, "path")
    }
    assert CSP_REPORT_PATHS <= registered


# --- the middleware itself -------------------------------------------------


@pytest.fixture
def middleware_enforcing(monkeypatch):
    """Run ``enforce_authentication`` the way live runs it."""
    monkeypatch.delenv("TESTING", raising=False)
    monkeypatch.setattr(config.settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(main.settings, "AUTH_ENABLED", True)
    yield


def _call_middleware(path, method="POST", headers=None):
    """Drive the middleware for one request and return what it did.

    Returns ``"passed"`` if the request reached the route, or the status code of
    the response the middleware produced instead.
    """
    raw_headers = [
        (key.lower().encode(), value.encode())
        for key, value in (headers or {}).items()
    ]
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": method,
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "scheme": "http",
        "headers": raw_headers,
        "client": ("192.0.2.50", 54321),
        "server": ("192.0.2.225", 3022),
    }
    reached = {}

    async def call_next(_request):
        reached["yes"] = True
        return JSONResponse(status_code=200, content={"ok": True})

    response = asyncio.run(main.enforce_authentication(Request(scope), call_next))
    if reached.get("yes"):
        return "passed"
    return response.status_code


def test_ingest_reaches_the_route_without_a_jwt(middleware_enforcing):
    for path in sorted(INGEST_PATHS):
        assert _call_middleware(path) == "passed", path


def test_reauth_reaches_the_route_without_a_jwt(middleware_enforcing):
    """#433: the whole point is that a bare navigation gets through.

    A browser navigating to the "Sign in again" link sends no Authorization
    header, so a 401 here would make the button look broken and leave the user
    with no way out of an expired Cloudflare Access session.
    """
    for path in sorted(REAUTH_PATHS):
        assert _call_middleware(path, method="GET") == "passed", path


# Representative of each router group, including the ones that look most like
# the ingest path.
@pytest.mark.parametrize(
    "path",
    [
        "/api/batches",
        "/api/recipes",
        "/api/devices",
        "/api/devices/1",
        "/api/devices/1/token",
        "/api/fermentation/readings/1",
        "/api/batches/1/fermentation/readings",
        "/api/users",
        "/api/suppliers",
        "/api/settings",
        "/api/homeassistant/batches",
        "/batches",
        "/devices",
    ],
)
def test_every_other_api_path_still_answers_401(path, middleware_enforcing):
    assert _call_middleware(path) == 401
    assert _call_middleware(path, method="GET") == 401


@pytest.mark.parametrize(
    "path",
    [
        # The allowlist is matched by equality, so none of these are public --
        # not a child of the ingest path, not a sibling, not a near-miss.
        "/api/ingest",
        "/api/ingest/",
        "/api/ingest/tilt",
        "/api/ingest/ispindel/",
        "/api/ingest/ispindel/extra",
        "/api/ingest/ispindelx",
        "/ingest/ispindel/../devices",
        "/api/INGEST/ISPINDEL",
    ],
)
def test_no_neighbour_of_the_ingest_path_is_public(path, middleware_enforcing):
    assert _call_middleware(path) == 401


def test_every_public_path_is_reachable_without_a_jwt(middleware_enforcing):
    """The allowlist does what it says, for all of its entries."""
    for path in sorted(main._PUBLIC_AUTH_PATHS):
        assert _call_middleware(path, method="GET") == "passed", path


def test_a_garbage_jwt_is_still_rejected_everywhere_else(middleware_enforcing):
    assert _call_middleware(
        "/api/batches", headers={"Authorization": "Bearer not-a-jwt"}
    ) == 401


def test_a_device_token_is_not_accepted_as_a_jwt(middleware_enforcing):
    """A device token presented to a normal endpoint buys nothing.

    The token is a random string, not a signed JWT, so the middleware rejects
    it -- i.e. holding a device credential does not grant access to the API.
    """
    from utils.device_tokens import generate_token

    header = {"Authorization": f"Bearer {generate_token()}"}
    assert _call_middleware("/api/batches", headers=header) == 401
    assert _call_middleware("/api/devices", headers=header) == 401


def test_the_router_has_no_blanket_guard_on_the_ingest_route():
    """The second, independent guard: the router carries no dependency.

    If this ever gains one, the device cannot authenticate and ingest breaks --
    which is worth failing a test over rather than discovering from a flat
    fermentation curve.
    """
    ingest_routes = [
        route
        for route in main.app.routes
        if getattr(route, "path", None) == f"/api{ISPINDEL_INGEST_PATH}"
    ]
    assert ingest_routes, "the ingest route is not registered"
    for route in ingest_routes:
        names = {
            getattr(d.call if hasattr(d, "call") else d, "__name__", str(d))
            for d in getattr(route, "dependencies", [])
        }
        assert not {"require_active_user", "require_writer"} & names
