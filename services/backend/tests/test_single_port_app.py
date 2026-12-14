"""Routing contract of the single-container entrypoint (#377).

``asgi.SinglePortApp`` puts the API and the generated SPA on one port. These
tests pin the four things that break silently if the routing is wrong:

* a deep link and a browser refresh get the app shell, not a 404,
* an unknown ``/api/...`` path gets the API's JSON 404, not the app shell,
* ``/health`` stays the API's health check,
* a missing *asset* stays a 404, so a stale service worker or a bad build does
  not quietly receive HTML where it asked for JavaScript.
"""

import json
import os

import pytest
from fastapi.testclient import TestClient

import asgi
from asgi import SinglePortApp
from main import app as api_app

SHELL = "<!DOCTYPE html><html><head><title>HoppyBrew</title></head><body></body></html>"


@pytest.fixture()
def spa_dir(tmp_path):
    """A minimal stand-in for `nuxt generate`'s .output/public."""
    (tmp_path / "index.html").write_text(SHELL)
    (tmp_path / "_nuxt").mkdir()
    (tmp_path / "_nuxt" / "entry.abc123.js").write_text("export default 1\n")
    (tmp_path / "favicon.ico").write_bytes(b"\x00")
    (tmp_path / "secret.txt").write_text("not reachable from outside the root")
    return tmp_path


@pytest.fixture()
def client(spa_dir):
    return TestClient(SinglePortApp(api_app, spa_dir))


@pytest.fixture()
def api_only_client():
    """The same wrapper with no SPA: plain backend development, and the suite."""
    return TestClient(SinglePortApp(api_app, None))


def test_deep_link_serves_the_app_shell(client):
    """A refresh on a client-side route has to boot the app, not 404."""
    response = client.get("/batches/12")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert response.text == SHELL


def test_root_serves_the_app_shell(client):
    """`/` is the app, not the API's JSON heartbeat, once a SPA is present."""
    response = client.get("/")
    assert response.status_code == 200
    assert response.text == SHELL


def test_unknown_api_path_returns_json_404(client):
    """The SPA fallback must never swallow an API typo."""
    response = client.get("/api/not-a-real-endpoint")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert "detail" in json.loads(response.text)


def test_health_stays_on_the_api(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_api_route_still_answers_under_the_api_prefix(client):
    """`/api/health` is the same endpoint, reached through the API prefix."""
    assert client.get("/api/health").json()["status"] == "ok"


def test_the_reauth_bounce_is_reachable_only_under_the_api_prefix(client):
    """#433: `/api/reauth` is the only spelling the button may ever use.

    The route exists for Cloudflare Access to intercept as a top-level
    navigation, so the path has to reach the API through *this* layer. The bare
    spelling does not (and since #378 is not a route behind it either): it
    has no file extension, so this layer reads it as a client-side route and
    answers with the app shell -- and the service worker, whose denylist is
    `/^\\/api\\//`, would serve the cached shell for it before the request even
    left the browser. A well-meaning tidy-up of the button to the shorter path
    would therefore break the one way out of an expired session, silently and
    only for users whose session has expired. Hence this test.
    """
    through_api = client.get("/api/reauth?next=/dashboard", follow_redirects=False)
    assert through_api.status_code == 302
    assert through_api.headers["location"] == "/dashboard"

    bare = client.get("/reauth?next=/dashboard", follow_redirects=False)
    assert bare.status_code == 200
    assert bare.text == SHELL


def test_the_bare_reauth_spelling_is_a_404_when_there_is_no_spa(api_only_client):
    """With no SPA in front (plain backend development, and the test suite)
    every path reaches FastAPI, and FastAPI serves the API under /api only
    (#378): the bare spelling is a JSON 404, and the /api one still bounces."""
    bare = api_only_client.get("/reauth?next=/dashboard", follow_redirects=False)
    assert bare.status_code == 404

    through_api = api_only_client.get(
        "/api/reauth?next=/dashboard", follow_redirects=False
    )
    assert through_api.status_code == 302
    assert through_api.headers["location"] == "/dashboard"


@pytest.mark.parametrize(
    "path", ["/recipes", "/batches", "/settings", "/suppliers", "/references"]
)
def test_a_page_route_is_not_an_api_route_any_more(
    root_client, api_only_client, path
):
    """#378: these are the SPA's pages, and they used to be API endpoints too.

    That collision was the first reason the SPA has to be served by a wrapper
    in front of FastAPI. With the root mount gone the API answers them only
    under /api, so a page path that reaches FastAPI is a plain 404 rather than
    a JSON array handed to a browser that asked for a page.

    ``root_client`` is here for its set-up only: the ``/api`` half reads the
    database, and that fixture is what points the app at the test one whatever
    an earlier test module left in ``dependency_overrides``.
    """
    assert api_only_client.get(path).status_code == 404
    assert api_only_client.get(f"/api{path}").status_code == 200


def test_missing_asset_is_a_404_not_the_shell(client):
    """A path that looks like a file keeps its 404 (stale SW, bad build)."""
    response = client.get("/_nuxt/gone.js")
    assert response.status_code == 404
    assert SHELL not in response.text


def test_build_assets_are_immutable(client):
    response = client.get("/_nuxt/entry.abc123.js")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=31536000, immutable"


def test_the_shell_must_revalidate(client):
    """Otherwise a cached shell keeps loading the previous deploy's chunks."""
    assert client.get("/").headers["cache-control"] == "no-cache"
    assert client.get("/batches/12").headers["cache-control"] == "no-cache"


def test_non_hashed_files_revalidate(client):
    assert client.get("/favicon.ico").headers["cache-control"] == "no-cache"


def test_legacy_paths_redirect(client):
    """#243 removed these pages; the Nitro redirects moved here."""
    for old, new in (("/styles", "/beer-styles"), ("/createRecipe", "/recipes/newRecipe")):
        response = client.get(old, follow_redirects=False)
        assert response.status_code == 302
        assert response.headers["location"] == new


def test_a_write_to_an_unknown_path_is_not_the_shell(client):
    """Only navigations get HTML.

    A POST outside `/api` reaches the static layer, which serves files and
    nothing else, so it is a 405 - not an app shell that would make a mistyped
    write look like it had arrived somewhere.
    """
    response = client.post("/nope", json={})
    assert response.status_code == 405
    assert SHELL not in response.text


def test_the_static_root_cannot_be_escaped(client):
    """No request may read files outside the generated SPA directory."""
    for path in ("/../config.py", "/%2e%2e/config.py", "/..%2fconfig.py"):
        response = client.get(path)
        assert response.status_code in (200, 404), path
        assert "SECRET_KEY" not in response.text, path


def test_without_a_spa_everything_goes_to_the_api(api_only_client):
    """`asgi:app` is a drop-in for `main:app` when the image has no SPA."""
    root = api_only_client.get("/")
    assert root.status_code == 200
    assert root.json()["status"] == "online"
    assert api_only_client.get("/health").json()["status"] == "ok"


def test_api_paths_are_classified_exactly():
    """Guard the prefix list: `/apiary` is not an API path, `/api/x` is."""
    assert asgi.is_api_path("/api")
    assert asgi.is_api_path("/api/recipes")
    assert asgi.is_api_path("/health")
    assert asgi.is_api_path("/openapi.json")
    assert asgi.is_api_path("/docs")
    assert not asgi.is_api_path("/apiary")
    assert not asgi.is_api_path("/batches/12")
    assert not asgi.is_api_path("/")


def test_spa_directory_ignores_a_directory_without_a_shell(tmp_path, monkeypatch):
    """A half-copied image serves a working API instead of blank 404s."""
    monkeypatch.setenv("HOPPYBREW_STATIC_DIR", str(tmp_path))
    assert asgi.spa_directory() is None
    (tmp_path / "index.html").write_text(SHELL)
    assert asgi.spa_directory() == tmp_path


# ---------------------------------------------------------------------------
# Compression of the built assets (#380)
# ---------------------------------------------------------------------------
#
# The bundle is ~2 MB of JavaScript and was served as it lies on disk. The test
# client decodes gzip transparently, so these look at the headers and at
# ``num_bytes_downloaded`` (the bytes on the wire) rather than at the body alone.

BIG_JS = "".join(f"export const value{i} = {i} * {i};\n" for i in range(8000))
BIG_NAME = "/_nuxt/big.def456.js"
GZIP = {"accept-encoding": "gzip"}
PLAIN = {"accept-encoding": "identity"}


@pytest.fixture()
def big_client(spa_dir):
    (spa_dir / "_nuxt" / "big.def456.js").write_text(BIG_JS)
    # Fonts and images are compressed formats already; random bytes stand in.
    (spa_dir / "_nuxt" / "font.aaa111.woff2").write_bytes(os.urandom(8192))
    return TestClient(SinglePortApp(api_app, spa_dir))


def test_a_text_asset_is_gzipped_for_a_client_that_accepts_it(big_client):
    response = big_client.get(BIG_NAME, headers=GZIP)
    assert response.status_code == 200
    assert response.headers["content-encoding"] == "gzip"
    assert response.headers["vary"] == "Accept-Encoding"  # once, not twice
    assert response.text == BIG_JS
    assert response.num_bytes_downloaded < len(BIG_JS) / 3
    # What was true of the asset before is still true of it.
    assert response.headers["content-type"].startswith("text/javascript")
    assert response.headers["cache-control"] == "public, max-age=31536000, immutable"


def test_a_client_that_does_not_accept_gzip_gets_the_file_as_it_is(big_client):
    response = big_client.get(BIG_NAME, headers=PLAIN)
    assert response.status_code == 200
    assert "content-encoding" not in response.headers
    assert response.headers["content-length"] == str(len(BIG_JS))
    assert response.num_bytes_downloaded == len(BIG_JS)
    assert response.text == BIG_JS
    # Still varies: a cache must not give this body's sibling to the wrong client.
    assert response.headers["vary"] == "Accept-Encoding"


def test_a_range_request_is_answered_from_the_uncompressed_file(big_client):
    """Offsets in a ``Range`` are offsets into the file, so no gzip there."""
    response = big_client.get(BIG_NAME, headers={**GZIP, "range": "bytes=10-109"})
    assert response.status_code == 206
    assert "content-encoding" not in response.headers
    assert response.headers["content-range"] == f"bytes 10-109/{len(BIG_JS)}"
    assert response.headers["vary"] == "Accept-Encoding"
    assert response.content == BIG_JS.encode()[10:110]


def test_a_head_request_is_not_compressed(big_client):
    response = big_client.head(BIG_NAME, headers=GZIP)
    assert response.status_code == 200
    assert "content-encoding" not in response.headers
    assert response.headers["content-length"] == str(len(BIG_JS))


def test_an_already_compressed_format_is_left_alone(big_client):
    response = big_client.get("/_nuxt/font.aaa111.woff2", headers=GZIP)
    assert response.status_code == 200
    assert "content-encoding" not in response.headers
    assert response.headers["content-length"] == "8192"


def test_a_tiny_asset_is_not_worth_compressing(big_client):
    response = big_client.get("/_nuxt/entry.abc123.js", headers=GZIP)
    assert response.status_code == 200
    assert "content-encoding" not in response.headers
    assert response.text == "export default 1\n"


def test_the_app_shell_is_gzipped_on_a_deep_link(spa_dir):
    shell = SHELL + "<!-- " + "payload " * 500 + "-->"
    (spa_dir / "index.html").write_text(shell)
    client = TestClient(SinglePortApp(api_app, spa_dir))
    for path in ("/", "/batches/12"):
        response = client.get(path, headers=GZIP)
        assert response.headers["content-encoding"] == "gzip", path
        assert response.text == shell, path
        assert response.headers["cache-control"] == "no-cache", path


def test_a_gzipped_asset_still_revalidates_but_cannot_be_range_spliced(big_client):
    """The gzip and the plain body are two variants of one file.

    They must not share a strong validator, so the compressed answer carries a
    weak ETag: ``If-None-Match`` still gets its 304, and an ``If-Range`` made
    from it is refused (the whole plain file comes back, not a slice).
    """
    plain_etag = big_client.get(BIG_NAME, headers=PLAIN).headers["etag"]
    gzip_etag = big_client.get(BIG_NAME, headers=GZIP).headers["etag"]
    assert not plain_etag.startswith("W/")
    assert gzip_etag == f"W/{plain_etag}"

    revalidated = big_client.get(BIG_NAME, headers={**GZIP, "if-none-match": gzip_etag})
    assert revalidated.status_code == 304

    spliced = big_client.get(
        BIG_NAME, headers={"range": "bytes=10-109", "if-range": gzip_etag}
    )
    assert spliced.status_code == 200
    assert spliced.content == BIG_JS.encode()


def test_api_responses_are_not_touched_by_the_static_compression(big_client):
    response = big_client.get("/api/health", headers=GZIP)
    assert response.status_code == 200
    assert "content-encoding" not in response.headers
    assert response.json()["status"] == "ok"
