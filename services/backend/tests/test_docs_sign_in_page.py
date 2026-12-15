"""A signed-out browser opening /docs or /redoc gets a page, not JSON (2.1.1).

It used to get the API's bare ``{"detail":"Not authenticated"}``. A request
that asks for HTML now gets a short "Sign in to HoppyBrew first" page with a
link to the app, still with the 401. ``/openapi.json`` and API clients keep
the JSON. The middleware is driven directly, as live runs it
(``TESTING`` removed, auth on), like ``test_ingest_auth_exception.py``.
"""

import asyncio
import json

import pytest
from starlette.requests import Request
from starlette.responses import JSONResponse

import config
import main

BROWSER = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"


@pytest.fixture
def middleware_enforcing(monkeypatch):
    monkeypatch.delenv("TESTING", raising=False)
    monkeypatch.setattr(config.settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(main.settings, "AUTH_ENABLED", True)
    yield


def _respond(path, accept=None, cookie=None):
    headers = []
    if accept is not None:
        headers.append((b"accept", accept.encode()))
    if cookie is not None:
        headers.append((b"cookie", cookie.encode()))
    scope = {
        "type": "http", "http_version": "1.1", "method": "GET",
        "path": path, "raw_path": path.encode(), "query_string": b"",
        "root_path": "", "scheme": "http", "headers": headers,
        "client": ("192.0.2.50", 54321), "server": ("192.0.2.10", 8000),
    }

    async def call_next(_request):
        return JSONResponse(status_code=200, content={"reached": True})

    return asyncio.run(main.enforce_authentication(Request(scope), call_next))


@pytest.mark.parametrize("path", ["/docs", "/redoc"])
def test_a_browser_gets_a_sign_in_page_with_the_401(middleware_enforcing, path):
    response = _respond(path, accept=BROWSER)
    assert response.status_code == 401
    assert response.headers["content-type"].startswith("text/html")
    body = response.body.decode()
    assert "Sign in to HoppyBrew first" in body
    assert '<a href="/">' in body
    assert "Not authenticated" not in body


def test_an_expired_session_gets_the_page_too(middleware_enforcing):
    from auth import AUTH_COOKIE_NAME

    response = _respond("/docs", accept=BROWSER, cookie=f"{AUTH_COOKIE_NAME}=not-a-token")
    assert response.status_code == 401
    assert "Sign in to HoppyBrew first" in response.body.decode()


@pytest.mark.parametrize("accept", [None, "application/json", "*/*"])
def test_an_api_client_still_gets_json_from_the_docs(middleware_enforcing, accept):
    response = _respond("/docs", accept=accept)
    assert response.status_code == 401
    assert json.loads(response.body) == {"detail": "Not authenticated"}


def test_openapi_json_stays_json_even_for_a_browser(middleware_enforcing):
    response = _respond("/openapi.json", accept=BROWSER)
    assert response.status_code == 401
    assert json.loads(response.body) == {"detail": "Not authenticated"}


def test_an_api_path_stays_json_for_a_browser(middleware_enforcing):
    response = _respond("/api/batches", accept=BROWSER)
    assert response.status_code == 401
    assert json.loads(response.body) == {"detail": "Not authenticated"}


def test_a_signed_in_browser_still_reaches_the_docs(middleware_enforcing):
    from auth import AUTH_COOKIE_NAME, create_access_token

    token = create_access_token({"sub": "admin"})
    response = _respond("/docs", accept=BROWSER, cookie=f"{AUTH_COOKIE_NAME}={token}")
    assert response.status_code == 200


def test_no_page_when_the_docs_are_off(middleware_enforcing, monkeypatch):
    monkeypatch.setattr(main.app, "docs_url", None)
    monkeypatch.setattr(main.app, "redoc_url", None)
    response = _respond("/docs", accept=BROWSER)
    assert response.status_code == 401
    assert json.loads(response.body) == {"detail": "Not authenticated"}
