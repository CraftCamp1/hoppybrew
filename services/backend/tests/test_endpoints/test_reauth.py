"""``GET /api/reauth?next=...``: the Cloudflare Access sign-in bounce (#433).

Two things are under test and they pull in opposite directions.

**It has to work.** This route is the only way out of an expired Access session
for someone whose service worker is serving the cached shell. If it loses the
query string, or answers anything but a 302, the user signs in and lands
somewhere other than the page they were reading.

**It must not become an open redirect.** It lives on a hostname behind
Cloudflare Access, so a link to it carries a trust an arbitrary phishing link
does not: "you need to sign in again" is exactly the story the real fault tells,
which makes a crafted ``next`` unusually plausible. Every shape below that could
take a browser off this origin has to come back as ``/`` -- and the refusals are
written out one by one rather than as a loop over a regex, because the whole
risk is in the shapes nobody thought of.

Note that validation never raises: a refused ``next`` still signs the user in and
puts them on the dashboard. An error page would punish the user for a parameter
they did not type, and on this path they have just proved who they are.
"""

import pytest

from api.endpoints.reauth import REAUTH_FALLBACK, safe_next_path


@pytest.fixture
def client(root_client):
    """This module writes its URLs in full, ``/api/reauth`` included.

    The suite's usual ``client`` prepends ``/api`` (see conftest); here the
    spelling of the path is part of what is under test -- it is the URL
    Cloudflare Access records and sends the browser back to -- so the tests use
    the client with no prefix and say exactly what they request.
    """
    return root_client


# ``client`` follows redirects by default, which would chase the 302 into the
# SPA; every test here wants to read the Location header instead.
def _get(client, url):
    return client.get(url, follow_redirects=False)


# --- the good paths --------------------------------------------------------


def test_no_next_lands_on_the_app_root(client):
    response = _get(client, "/api/reauth")
    assert response.status_code == 302
    assert response.headers["location"] == "/"


def test_an_empty_next_lands_on_the_app_root(client):
    response = _get(client, "/api/reauth?next=")
    assert response.status_code == 302
    assert response.headers["location"] == "/"


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/dashboard",
        "/batches/12",
        "/recipes/newRecipe",
        "/beer-styles",
        "/settings/devices",
        # A trailing slash, a hyphen, a capital letter and a digit: all ordinary
        # in this app's routes.
        "/profiles/mash/",
    ],
)
def test_an_in_app_path_is_where_the_user_lands(client, path):
    response = _get(client, f"/api/reauth?next={path}")
    assert response.status_code == 302
    assert response.headers["location"] == path


@pytest.mark.parametrize(
    "path",
    [
        "/batches/12?tab=notes",
        "/recipes?view=cards&sort=name",
        "/batches?status=fermenting",
    ],
)
def test_a_query_string_survives(client, path):
    """The parameter exists to put the user back where they were, and "where"
    includes which tab was open (``?tab=notes`` is a real HoppyBrew URL)."""
    response = client.get(
        "/api/reauth", params={"next": path}, follow_redirects=False
    )
    assert response.status_code == 302
    assert response.headers["location"] == path


def test_the_redirect_is_never_cached(client):
    """A cached copy of this 302 would send a later visitor to a stale page."""
    response = _get(client, "/api/reauth?next=/dashboard")
    assert "no-store" in response.headers["cache-control"]


# --- the refusals ----------------------------------------------------------


# Every one of these would, if echoed into a Location header, take the browser
# somewhere that is not HoppyBrew.
OPEN_REDIRECT_SHAPES = [
    # Protocol-relative: the classic. No scheme, so it looks like a path.
    "//evil.example.com",
    "//evil.example.com/login",
    # Browsers normalise a backslash to a slash in the authority position, so
    # these are the same attack wearing a different hat.
    "/\\evil.example.com",
    "/\\/evil.example.com",
    "\\\\evil.example.com",
    "/..\\\\evil.example.com",
    # A real scheme, with and without the slashes.
    "https://evil.example.com",
    "http://evil.example.com",
    "http:/evil.example.com",
    "//evil.example.com:8080",
    # Schemes that execute rather than navigate.
    "javascript:alert(1)",
    "javascript:/**/alert(1)",
    "data:text/html,<script>alert(1)</script>",
    "vbscript:msgbox(1)",
    # Percent-encoded slashes. The undecoded form is a harmless path, which is
    # why decoding before judging matters.
    "/%2f%2fevil.example.com",
    "/%2F%2Fevil.example.com",
    "/%5cevil.example.com",
    "/%5C%5Cevil.example.com",
    # Double-encoded, for a validator that decodes exactly once.
    "/%252f%252fevil.example.com",
    # Characters browsers delete from a URL before resolving it: each of these
    # becomes "//evil.example.com" in the address bar.
    "/\t/evil.example.com",
    "/\n/evil.example.com",
    "/\r/evil.example.com",
    "/%09/evil.example.com",
    "/%0a/evil.example.com",
    "/%0d%0a/evil.example.com",
    # Header injection: a newline mid-value. Refused rather than stripped --
    # stripping would redirect to the invented path
    # "/dashboardX-Injected: 1", which is same-origin and therefore harmless,
    # but it is still a URL nobody chose. See safe_next_path's docstring.
    "/dashboard\r\nX-Injected: 1",
    # Trailing whitespace, which a browser drops: the value did not come from
    # this app, so it is not honoured.
    "/dashboard ",
    # No leading slash at all, so the browser would resolve it relative to the
    # current directory -- or, for the first two, as a host.
    "evil.example.com",
    "dashboard",
    "",
    " ",
    # Whitespace in front of a protocol-relative URL (leading space is stripped
    # by the browser too).
    "  //evil.example.com",
    "\t//evil.example.com",
]


@pytest.mark.parametrize("shape", OPEN_REDIRECT_SHAPES)
def test_every_open_redirect_shape_lands_on_the_app_root(client, shape):
    response = client.get(
        "/api/reauth", params={"next": shape}, follow_redirects=False
    )
    assert response.status_code == 302
    assert response.headers["location"] == REAUTH_FALLBACK


@pytest.mark.parametrize("shape", OPEN_REDIRECT_SHAPES)
def test_the_validator_refuses_each_shape_on_its_own(shape):
    """The same assertion against the function, so a failure says which rule
    broke without a request in the way."""
    assert safe_next_path(shape) == REAUTH_FALLBACK


def test_the_validator_passes_an_ordinary_path_through_unchanged(client):
    """No rewriting, no re-encoding: a path that is safe is sent as given.

    This is the other half of the refusal tests. A validator that mangled good
    input would be just as broken, and quietly so.
    """
    assert safe_next_path("/batches/12?tab=notes") == "/batches/12?tab=notes"
    assert safe_next_path(None) == REAUTH_FALLBACK


def test_no_location_header_ever_leaves_this_origin(client):
    """One blunt assertion over the whole corpus, good and bad.

    Written deliberately as "starts with exactly one slash" rather than
    "is not in my list of bad things": it is the property that matters, and it
    would catch a shape this file never imagined.
    """
    for shape in OPEN_REDIRECT_SHAPES + ["/dashboard", "/batches/12?tab=notes"]:
        response = client.get(
            "/api/reauth", params={"next": shape}, follow_redirects=False
        )
        location = response.headers["location"]
        assert location.startswith("/"), (shape, location)
        assert not location.startswith("//"), (shape, location)
        assert "\\" not in location, (shape, location)
        assert ":" not in location.split("/")[0], (shape, location)


# --- the one spelling of the path ------------------------------------------


def test_the_bare_spelling_is_gone(client):
    """``api/router.py`` is mounted under ``/api`` only (#378), so ``/reauth``
    is not a route. It was never reachable in the shipped image anyway, where
    the SPA layer in front claims it -- see tests/test_single_port_app.py.
    """
    response = _get(client, "/reauth?next=/dashboard")
    assert response.status_code == 404


def test_it_is_not_in_the_openapi_schema(client):
    """It is plumbing for a browser, not an API anyone should call."""
    schema = client.get("/openapi.json").json()
    assert "/reauth" not in schema["paths"]
    assert "/api/reauth" not in schema["paths"]
