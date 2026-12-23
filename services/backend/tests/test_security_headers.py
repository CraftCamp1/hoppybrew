"""Security headers and the Content-Security-Policy (#574).

``SecurityHeadersMiddleware`` wraps the single-port app (asgi.py), so these
drive it the same way: around ``SinglePortApp`` with a stand-in SPA build.
"""

import base64
import hashlib

import pytest
from fastapi.testclient import TestClient
from starlette.responses import FileResponse, Response

from asgi import SinglePortApp
from main import app as api_app
from utils import client_ip as client_ip_module
from utils.security_headers import (
    NUXT_404_SCRIPT,
    PERMISSIONS_POLICY,
    SecurityHeadersMiddleware,
    build_csp,
    hashes_in_html,
    inline_script_hashes,
)

CONFIG_SCRIPT = (
    'window.__NUXT__={};window.__NUXT__.config={public:{API_BASE_URL:"/api"},'
    'app:{baseURL:"/",buildId:"b-1",buildAssetsDir:"/_nuxt/",cdnURL:""}}'
)
IMPORT_MAP = '{"imports":{"#entry":"/_nuxt/entry.abc123.js"}}'
SHELL = (
    "<!DOCTYPE html><html><head><title>HoppyBrew</title>"
    f'<script type="importmap">{IMPORT_MAP}</script>'
    '<script type="module" src="/_nuxt/entry.abc123.js" crossorigin></script>'
    "</head><body><div id=\"__nuxt\"></div>"
    f"<script>{CONFIG_SCRIPT}</script>"
    '<script type="application/json" data-nuxt-data="nuxt-app" id="__NUXT_DATA__">[1]</script>'
    "</body></html>"
)

CSP = "content-security-policy"
CSP_RO = "content-security-policy-report-only"


def _sha(text):
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode()).digest()).decode() + "'"


@pytest.fixture()
def spa_dir(tmp_path):
    (tmp_path / "index.html").write_text(SHELL)
    (tmp_path / "login").mkdir()
    (tmp_path / "login" / "index.html").write_text(SHELL)
    (tmp_path / "_nuxt").mkdir()
    (tmp_path / "_nuxt" / "entry.abc123.js").write_text("export default 1\n")
    return tmp_path


def _client(spa_dir, client=("testclient", 50000), **kwargs):
    wrapped = SecurityHeadersMiddleware(
        SinglePortApp(api_app, spa_dir),
        script_hashes=inline_script_hashes(spa_dir),
        **kwargs,
    )
    return TestClient(wrapped, client=client)


@pytest.fixture()
def client(spa_dir):
    return _client(spa_dir)


# ---------------------------------------------------------------------------
# The fixed headers, on every kind of response
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "method,path,status",
    [
        ("GET", "/", 200),  # the app shell
        ("GET", "/batches/12", 200),  # a deep link (shell fallback)
        ("GET", "/_nuxt/entry.abc123.js", 200),  # a build asset
        ("GET", "/_nuxt/missing.js", 404),  # a missing asset
        ("GET", "/styles", 302),  # a legacy redirect
        ("GET", "/health", 200),  # the API, outside /api
        ("GET", "/api/health", 200),  # the API
        ("GET", "/api/no-such-thing", 404),  # an API 404
        ("POST", "/api/auth/token", 422),  # an API validation error
    ],
)
def test_every_response_carries_the_headers(client, method, path, status):
    response = client.request(method, path, follow_redirects=False)
    assert response.status_code == status
    h = response.headers
    assert h["x-content-type-options"] == "nosniff"
    assert h["x-frame-options"] == "DENY"
    assert h["referrer-policy"] == "strict-origin-when-cross-origin"
    assert h["permissions-policy"] == PERMISSIONS_POLICY
    assert CSP_RO in h and CSP not in h


def test_api_json_body_is_unchanged(client):
    response = client.get("/api/health")
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["status"] == "ok"


def test_permissions_policy_denies_unused_features_and_leaves_the_player_alone():
    for feature in ("camera", "microphone", "geolocation", "payment", "usb"):
        assert f"{feature}=()" in PERMISSIONS_POLICY
    # The YouTube embed asks for these; denying them would break it.
    for feature in ("autoplay", "fullscreen", "picture-in-picture", "encrypted-media"):
        assert feature not in PERMISSIONS_POLICY


def test_a_header_the_response_set_itself_is_kept():
    async def app(scope, receive, send):
        await Response(
            "x", headers={"X-Frame-Options": "SAMEORIGIN", "Content-Security-Policy-Report-Only": "own"}
        )(scope, receive, send)

    response = TestClient(SecurityHeadersMiddleware(app)).get("/")
    assert response.headers["x-frame-options"] == "SAMEORIGIN"
    assert response.headers[CSP_RO] == "own"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_a_file_download_is_untouched(tmp_path):
    """Attachments and exports are FileResponses with a Content-Disposition."""
    payload = b"%PDF-1.4 not really\n" * 100
    (tmp_path / "a.pdf").write_bytes(payload)

    async def app(scope, receive, send):
        await FileResponse(
            tmp_path / "a.pdf", filename="brew log.pdf", media_type="application/pdf"
        )(scope, receive, send)

    response = TestClient(SecurityHeadersMiddleware(app)).get("/")
    assert response.content == payload
    assert response.headers["content-type"] == "application/pdf"
    assert "attachment" in response.headers["content-disposition"]
    assert response.headers["content-length"] == str(len(payload))
    assert response.headers["x-content-type-options"] == "nosniff"


# ---------------------------------------------------------------------------
# The policy
# ---------------------------------------------------------------------------
def _directives(policy):
    out = {}
    for part in policy.split(";"):
        name, *values = part.split()
        out[name] = values
    return out


def test_the_policy_is_tight(client):
    d = _directives(client.get("/").headers[CSP_RO])
    assert d["default-src"] == ["'self'"]
    assert "'unsafe-inline'" not in d["script-src"]
    assert "'unsafe-eval'" not in d["script-src"]
    assert d["script-src"][0] == "'self'"
    assert "https://www.youtube.com" in d["script-src"]
    assert d["frame-src"] == ["https://www.youtube-nocookie.com"]
    assert d["connect-src"] == ["'self'", "https://api.exchangerate-api.com"]
    assert d["object-src"] == ["'none'"]
    assert d["base-uri"] == ["'none'"]
    assert d["frame-ancestors"] == ["'none'"]
    assert d["worker-src"] == ["'self'"]
    assert d["manifest-src"] == ["'self'"]
    assert d["report-uri"] == ["/api/csp-report"]
    assert "report-to" not in d  # see utils/security_headers.py
    # blob: for a journal photo that has not been uploaded yet, as a picture only.
    assert [name for name, values in d.items() if "blob:" in values] == ["img-src"]
    # No wildcard host anywhere but img-src (pasted recipe photo URLs).
    for name, values in d.items():
        if name != "img-src":
            assert "https:" not in values and "*" not in values, name


def test_the_spa_inline_scripts_are_allowed_by_hash(client):
    d = _directives(client.get("/").headers[CSP_RO])
    assert _sha(IMPORT_MAP) in d["script-src"]
    assert _sha(CONFIG_SCRIPT) in d["script-src"]
    # Two executable inline scripts from the HTML plus Nuxt's 404-page script;
    # the JSON payload and the src= script are not hashed.
    assert _sha(NUXT_404_SCRIPT) in d["script-src"]
    assert len([v for v in d["script-src"] if v.startswith("'sha256-")]) == 3


def test_hashes_in_html_skips_data_blocks_and_external_scripts():
    html = (
        '<script src="/a.js"></script>'
        '<script type="application/json">{"a":1}</script>'
        '<script type="application/ld+json">{}</script>'
        "<script>one()</script>"
        "<SCRIPT TYPE='module'>two()</SCRIPT>"
        "<script type=text/javascript>three()</script>"
        "<script></script>"
    )
    assert hashes_in_html(html) == [_sha("one()"), _sha("two()"), _sha("three()")]


def test_no_spa_means_no_hashes():
    assert inline_script_hashes(None) == ()
    assert build_csp(()).count("sha256-") == 1  # only Nuxt's 404 script


@pytest.mark.parametrize(
    "mode,present,absent",
    [
        ("report-only", CSP_RO, CSP),
        ("enforce", CSP, CSP_RO),
    ],
)
def test_csp_mode(spa_dir, mode, present, absent):
    response = _client(spa_dir, csp_mode=mode).get("/")
    assert present in response.headers
    assert absent not in response.headers


def test_csp_off_keeps_the_other_headers(spa_dir):
    response = _client(spa_dir, csp_mode="off").get("/")
    assert CSP not in response.headers and CSP_RO not in response.headers
    assert response.headers["x-frame-options"] == "DENY"


def test_an_unknown_csp_mode_falls_back_to_report_only(spa_dir):
    response = _client(spa_dir, csp_mode="block-everything").get("/")
    assert CSP_RO in response.headers and CSP not in response.headers


# ---------------------------------------------------------------------------
# HSTS: only over HTTPS, and proxy headers only from a trusted proxy
# ---------------------------------------------------------------------------
@pytest.fixture()
def lan_proxy_trusted():
    saved = client_ip_module.trusted_networks()
    client_ip_module.set_trusted_networks("127.0.0.0/8,192.0.2.225")
    yield
    client_ip_module.set_trusted_networks([str(n) for n in saved])


def test_no_hsts_over_plain_http(spa_dir, lan_proxy_trusted):
    response = _client(spa_dir, client=("192.0.2.225", 1)).get("/")
    assert "strict-transport-security" not in response.headers


def test_hsts_when_cloudflare_says_https_through_a_trusted_proxy(spa_dir, lan_proxy_trusted):
    response = _client(spa_dir, client=("192.0.2.225", 1), hsts_max_age=31536000).get(
        "/", headers={"CF-Visitor": '{"scheme":"https"}', "X-Forwarded-Proto": "http"}
    )
    assert response.headers["strict-transport-security"] == "max-age=31536000"


def test_hsts_from_x_forwarded_proto_through_a_trusted_proxy(spa_dir, lan_proxy_trusted):
    response = _client(spa_dir, client=("127.0.0.1", 1)).get(
        "/api/health", headers={"X-Forwarded-Proto": "https"}
    )
    hsts = response.headers["strict-transport-security"]
    assert "preload" not in hsts and "includeSubDomains" not in hsts


def test_no_hsts_when_an_untrusted_client_claims_https(spa_dir, lan_proxy_trusted):
    response = _client(spa_dir, client=("192.0.2.50", 1)).get(
        "/", headers={"CF-Visitor": '{"scheme":"https"}', "X-Forwarded-Proto": "https"}
    )
    assert "strict-transport-security" not in response.headers


def test_hsts_when_the_socket_itself_is_https(spa_dir):
    wrapped = SecurityHeadersMiddleware(SinglePortApp(api_app, spa_dir), hsts_max_age=600)
    response = TestClient(wrapped, base_url="https://testserver").get("/")
    assert response.headers["strict-transport-security"] == "max-age=600"


def test_hsts_max_age_zero_turns_it_off(spa_dir):
    wrapped = SecurityHeadersMiddleware(SinglePortApp(api_app, spa_dir), hsts_max_age=0)
    response = TestClient(wrapped, base_url="https://testserver").get("/")
    assert "strict-transport-security" not in response.headers


def test_the_shipped_asgi_app_is_wrapped():
    import asgi

    assert isinstance(asgi.app, SecurityHeadersMiddleware)
