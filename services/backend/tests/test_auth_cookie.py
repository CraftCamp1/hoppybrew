"""The browser's session cookie and its CSRF guard (#614).

Until #614 the browser kept its JWT in ``localStorage`` and sent it as a bearer
header, so any script running in the app's origin could read it. Now
``POST /auth/token`` also hands the browser an ``HttpOnly`` cookie, and the
backend accepts that cookie wherever it accepts the bearer header.

A cookie is sent by the browser on its own, so it needs a CSRF rule a bearer
header does not: a request that changes something (any method but GET, HEAD and
OPTIONS) and is authenticated *by the cookie* must also carry the
``X-HoppyBrew-CSRF`` header. A cross-site form cannot add a header, and a
cross-site ``fetch`` that adds one needs a CORS preflight that only the
configured origins pass.

Scripts, devices and the quick-start guide keep using the bearer header, and
nothing about that changes: they never ask for the cookie and never need the
CSRF header.
"""

import asyncio

import pytest
from fastapi.responses import JSONResponse
from starlette.requests import Request

import auth
import config
import main
from auth import (
    AUTH_COOKIE_NAME,
    CSRF_HEADER,
    create_access_token,
    get_password_hash,
)
from Database.Models.users import Users, UserRole


PASSWORD = "cookie-pass-123"


@pytest.fixture
def auth_enabled(monkeypatch):
    """The router guards enforce, as on live (the suite runs with auth off)."""
    monkeypatch.setattr(config.settings, "AUTH_ENABLED", True)
    yield


def _make_user(db_session, username="brewer1", role=UserRole.brewer):
    user = Users(
        username=username,
        email=f"{username}@example.com",
        hashed_password=get_password_hash(PASSWORD),
        role=role,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    return user


def _login(client, username="brewer1", headers=None):
    return client.post(
        "/auth/token",
        data={"username": username, "password": PASSWORD},
        headers=headers or {},
    )


def _set_cookie_headers(response):
    return [
        value
        for key, value in response.headers.multi_items()
        if key.lower() == "set-cookie"
    ]


def _session_cookie(response):
    """The one Set-Cookie for the session cookie, as a lower-cased string."""
    found = [
        value
        for value in _set_cookie_headers(response)
        if value.startswith(f"{AUTH_COOKIE_NAME}=")
    ]
    assert len(found) == 1, _set_cookie_headers(response)
    return found[0]


def _cookie_value(set_cookie):
    return set_cookie.split(";", 1)[0].split("=", 1)[1]


def _cookie(token):
    return {"Cookie": f"{AUTH_COOKIE_NAME}={token}"}


BROWSER = {CSRF_HEADER: "1", "Origin": "https://hoppybrew.example"}


# --- signing in -------------------------------------------------------------


def test_a_script_signing_in_gets_the_token_and_no_cookie(client, db_session):
    """The quick-start guide, smoke script and e2e fixtures are unchanged."""
    _make_user(db_session)

    response = _login(client)

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert not any(
        value.startswith(f"{AUTH_COOKIE_NAME}=")
        for value in _set_cookie_headers(response)
    )


def test_the_app_signing_in_gets_an_httponly_lax_cookie(client, db_session):
    _make_user(db_session)

    response = _login(client, headers=BROWSER)

    assert response.status_code == 200
    cookie = _session_cookie(response)
    attributes = [part.strip().lower() for part in cookie.split(";")[1:]]
    assert "httponly" in attributes
    assert "samesite=lax" in attributes
    assert "path=/" in attributes
    assert "secure" in attributes  # the page was https
    # Lives exactly as long as the token inside it.
    max_age = config.settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    assert f"max-age={max_age}" in attributes
    # No Domain: the cookie belongs to this host only, never to siblings.
    assert not any(part.startswith("domain=") for part in attributes)


def test_the_cookie_holds_a_token_the_api_accepts(client, db_session):
    _make_user(db_session)
    token = _cookie_value(_session_cookie(_login(client, headers=BROWSER)))

    client.cookies.clear()
    me = client.get("/auth/me", headers=_cookie(token))

    assert me.status_code == 200
    assert me.json()["username"] == "brewer1"


def test_secure_is_left_off_for_a_plain_http_page_by_default(client, db_session):
    """``AUTH_COOKIE_SECURE=auto``: the LAN port and ``nuxt dev`` are plain HTTP.

    A browser refuses to store a ``Secure`` cookie that a plain-HTTP page asked
    for, so an always-Secure cookie would make signing in on
    ``http://<host>:3010`` look like it worked and then bounce straight back
    to the login page.
    """
    _make_user(db_session)

    response = _login(
        client, headers={CSRF_HEADER: "1", "Origin": "http://192.168.1.10:3010"}
    )

    attributes = [p.strip().lower() for p in _session_cookie(response).split(";")]
    assert "secure" not in attributes
    assert "httponly" in attributes


@pytest.mark.parametrize(
    "setting,origin,expected",
    [
        ("true", "http://192.168.1.10:3010", True),
        ("false", "https://hoppybrew.example", False),
        ("auto", "https://hoppybrew.example", True),
        ("auto", "http://localhost:3000", False),
    ],
)
def test_the_secure_setting(client, db_session, monkeypatch, setting, origin, expected):
    monkeypatch.setattr(config.settings, "AUTH_COOKIE_SECURE", setting)
    _make_user(db_session)

    response = _login(client, headers={CSRF_HEADER: "1", "Origin": origin})

    attributes = [p.strip().lower() for p in _session_cookie(response).split(";")]
    assert ("secure" in attributes) is expected


def test_a_cross_site_form_cannot_plant_a_session(client, db_session):
    """Login CSRF: a form on another site posting the attacker's password.

    A form cannot add a header, so the response sets no cookie and the
    victim's browser is not signed in as somebody else.
    """
    _make_user(db_session)

    response = _login(client, headers={"Origin": "https://evil.example"})

    assert response.status_code == 200  # the script path, as before
    assert not any(
        value.startswith(f"{AUTH_COOKIE_NAME}=")
        for value in _set_cookie_headers(response)
    )


def test_a_failed_sign_in_sets_no_cookie(client, db_session):
    _make_user(db_session)

    response = client.post(
        "/auth/token",
        data={"username": "brewer1", "password": "wrong"},
        headers=BROWSER,
    )

    assert response.status_code == 401
    assert _set_cookie_headers(response) == []


# --- signing out ------------------------------------------------------------


def test_logout_clears_the_cookie(client, db_session):
    _make_user(db_session)
    token = _cookie_value(_session_cookie(_login(client, headers=BROWSER)))

    response = client.post(
        "/auth/logout", headers={**_cookie(token), **BROWSER}
    )

    assert response.status_code == 204
    cleared = _session_cookie(response).lower()
    assert _cookie_value(cleared) in ("", '""')
    assert "max-age=0" in cleared
    assert "httponly" in cleared
    assert "path=/" in cleared


def test_logout_works_without_a_valid_session(client):
    """A cookie holding an expired token must still be removable."""
    response = client.post(
        "/auth/logout", headers={**_cookie("expired.not.valid"), **BROWSER}
    )

    assert response.status_code == 204
    assert "max-age=0" in _session_cookie(response).lower()


def test_logout_needs_the_csrf_header(client):
    """Otherwise any site could sign a HoppyBrew user out with a form."""
    response = client.post("/auth/logout", headers=_cookie("anything"))

    assert response.status_code == 403
    assert _set_cookie_headers(response) == []


# --- the router guards (cookie or bearer, CSRF on writes) --------------------


def test_cookie_authenticates_a_read(client, db_session, auth_enabled):
    _make_user(db_session)
    token = create_access_token({"sub": "brewer1"})

    response = client.get("/recipes", headers=_cookie(token))

    assert response.status_code == 200


def test_cookie_write_without_the_header_is_refused(client, db_session, auth_enabled):
    """The cross-site POST: the cookie rides along, the header cannot."""
    _make_user(db_session)
    token = create_access_token({"sub": "brewer1"})

    response = client.post(
        "/references",
        json={"name": "csrf", "url": "https://example.com/csrf"},
        headers=_cookie(token),
    )

    assert response.status_code == 403
    assert CSRF_HEADER in response.json()["detail"]


def test_cookie_write_with_the_header_goes_through(client, db_session, auth_enabled):
    _make_user(db_session)
    token = create_access_token({"sub": "brewer1"})

    response = client.post(
        "/references",
        json={"name": "ok", "url": "https://example.com/ok"},
        headers={**_cookie(token), CSRF_HEADER: "1"},
    )

    assert response.status_code in (200, 201), response.text


def test_bearer_write_needs_no_csrf_header(client, db_session, auth_enabled):
    """Scripts and API clients: an Authorization header is not ambient."""
    _make_user(db_session)
    token = create_access_token({"sub": "brewer1"})

    response = client.post(
        "/references",
        json={"name": "script", "url": "https://example.com/script"},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code in (200, 201), response.text


def test_the_bearer_header_wins_over_the_cookie(client, db_session, auth_enabled):
    """A bad bearer is not rescued by a good cookie: one credential per request."""
    _make_user(db_session)
    good = create_access_token({"sub": "brewer1"})

    response = client.get(
        "/recipes",
        headers={"Authorization": "Bearer not-a-jwt", **_cookie(good)},
    )

    assert response.status_code == 401


def test_get_current_user_reads_the_cookie(client, db_session):
    """``/auth/me`` is how the app now learns whether it is signed in."""
    _make_user(db_session)

    assert client.get("/auth/me").status_code == 401
    token = create_access_token({"sub": "brewer1"})
    assert client.get("/auth/me", headers=_cookie(token)).status_code == 200


# --- the middleware (what live runs) ----------------------------------------


@pytest.fixture
def middleware_enforcing(monkeypatch):
    monkeypatch.delenv("TESTING", raising=False)
    monkeypatch.setattr(config.settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(main.settings, "AUTH_ENABLED", True)
    yield


def _call_middleware(path, method="POST", headers=None):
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
        "server": ("192.0.2.10", 3010),
    }
    reached = {}

    async def call_next(_request):
        reached["yes"] = True
        return JSONResponse(status_code=200, content={"ok": True})

    response = asyncio.run(main.enforce_authentication(Request(scope), call_next))
    return "passed" if reached.get("yes") else response.status_code


def test_middleware_accepts_the_cookie_for_a_read(middleware_enforcing):
    token = create_access_token({"sub": "anyone"})
    assert _call_middleware("/api/batches", "GET", _cookie(token)) == "passed"


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_middleware_refuses_a_cookie_write_without_the_header(
    middleware_enforcing, method
):
    token = create_access_token({"sub": "anyone"})
    assert _call_middleware("/api/batches", method, _cookie(token)) == 403
    assert (
        _call_middleware("/api/batches", method, {**_cookie(token), CSRF_HEADER: "1"})
        == "passed"
    )


def test_middleware_refuses_a_cross_site_form_post(middleware_enforcing):
    """What a hostile page's ``<form method=post>`` actually sends."""
    token = create_access_token({"sub": "anyone"})
    headers = {
        **_cookie(token),
        "Origin": "https://evil.example",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    assert _call_middleware("/api/recipes", "POST", headers) == 403


def test_middleware_rejects_an_invalid_cookie(middleware_enforcing):
    assert _call_middleware("/api/batches", "GET", _cookie("not-a-jwt")) == 401


def test_middleware_still_takes_a_bearer_write_without_the_header(
    middleware_enforcing,
):
    token = create_access_token({"sub": "anyone"})
    headers = {"Authorization": f"Bearer {token}"}
    assert _call_middleware("/api/batches", "POST", headers) == "passed"


def test_middleware_lets_logout_through_without_a_session(middleware_enforcing):
    assert _call_middleware("/api/auth/logout", "POST", {CSRF_HEADER: "1"}) == "passed"


def test_device_ingest_ignores_the_session_cookie(middleware_enforcing):
    """Ingest is public; a stray cookie on it changes nothing."""
    path = next(iter(main._PUBLIC_AUTH_PATHS & {"/api/ingest/ispindel"}))
    assert _call_middleware(path, "POST", _cookie("junk")) == "passed"


# --- CORS: the half of the CSRF rule that lives in the browser ---------------


def test_an_unlisted_origin_is_not_allowed_to_send_the_csrf_header(root_client):
    """The custom header is only a CSRF defence because of this answer.

    A cross-origin ``fetch`` carrying ``X-HoppyBrew-CSRF`` is preflighted; the
    browser sends the real request only if the preflight names the origin.
    """
    response = root_client.options(
        "/api/recipes",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": CSRF_HEADER.lower(),
        },
    )
    assert response.headers.get("access-control-allow-origin") != "https://evil.example"
    assert response.headers.get("access-control-allow-origin") != "*"


def test_the_csrf_header_name_is_not_the_cloudflare_access_trigger():
    """``X-Requested-With`` makes Cloudflare Access answer 401 instead of 302.

    The app relies on that 302 turning into a thrown ``fetch`` to recognise an
    expired Access session (#433, ``composables/useApiNotice.ts``). Putting
    ``X-Requested-With`` on every write would turn those into 401s, which the
    app reads as "signed out".
    """
    assert CSRF_HEADER.lower() != "x-requested-with"
    assert auth.CSRF_HEADER == "X-HoppyBrew-CSRF"
