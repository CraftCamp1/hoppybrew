"""Tests for API rate limiting (issue #9).

The limiter is disabled under the test suite (TESTING=1), so these tests toggle
``limiter.enabled`` explicitly to exercise both the enforced and bypassed paths.
"""

import pytest
from starlette.datastructures import Headers

from rate_limit import limiter, client_key


class _FakeRequest:
    """Minimal stand-in for a Starlette Request for client_key()."""

    def __init__(self, headers, client_host="172.18.0.2"):
        # The default peer is on a Docker network, i.e. a trusted proxy under
        # the default TRUSTED_PROXIES (#574).
        self.headers = Headers(headers)
        self.client = type("Client", (), {"host": client_host})()


def test_client_key_prefers_cf_connecting_ip_over_spoofed_xff():
    # A forged leftmost X-Forwarded-For must not win over the Cloudflare header.
    req = _FakeRequest(
        {"cf-connecting-ip": "203.0.113.7", "x-forwarded-for": "1.2.3.4"}
    )
    assert client_key(req) == "203.0.113.7"


def test_client_key_ignores_rotating_xff_when_cf_present():
    # Same real client (CF-Connecting-IP); attacker rotates X-Forwarded-For per
    # request. Both must map to the SAME bucket so the #321 bypass is closed.
    r1 = _FakeRequest(
        {"cf-connecting-ip": "203.0.113.7", "x-forwarded-for": "9.9.9.1"}
    )
    r2 = _FakeRequest(
        {"cf-connecting-ip": "203.0.113.7", "x-forwarded-for": "9.9.9.2"}
    )
    assert client_key(r1) == client_key(r2) == "203.0.113.7"


def test_client_key_falls_back_to_socket_peer_without_proxy_headers():
    req = _FakeRequest({}, client_host="10.0.0.42")
    assert client_key(req) == "10.0.0.42"


def test_client_key_ignores_proxy_headers_from_an_untrusted_peer():
    """#574: a LAN client talking to the app port directly cannot pick its
    own bucket by sending the Cloudflare header (or XFF) itself."""
    for headers in (
        {"cf-connecting-ip": "203.0.113.7"},
        {"x-forwarded-for": "1.2.3.4"},
    ):
        req = _FakeRequest(headers, client_host="192.0.2.42")
        assert client_key(req) == "192.0.2.42"


@pytest.fixture
def rate_limiting_enabled():
    """Enable the limiter with a clean store, and restore afterwards."""
    limiter.reset()
    limiter.enabled = True
    try:
        yield
    finally:
        limiter.enabled = False
        limiter.reset()


def _post_login(client):
    """A login attempt with bad credentials (still counts against the limit)."""
    return client.post(
        "/auth/token", data={"username": "nobody", "password": "wrong"}
    )


def test_auth_endpoint_is_rate_limited(client, rate_limiting_enabled):
    """The 11th login attempt within the window is rejected with 429.

    Default auth limit is 10/minute; the first 10 hit the endpoint (401 for bad
    creds) and the next is throttled.
    """
    statuses = [_post_login(client).status_code for _ in range(12)]

    assert 429 in statuses, f"expected a 429, got {statuses}"
    # Everything up to the limit is the normal 401 (bad credentials), not 429.
    assert statuses[:10] == [401] * 10, statuses
    assert statuses[10] == 429, statuses


def test_no_rate_limit_when_disabled(client):
    """With the limiter disabled (suite default), bursts pass through untouched."""
    limiter.reset()
    statuses = [_post_login(client).status_code for _ in range(15)]
    assert 429 not in statuses, statuses
    assert all(s == 401 for s in statuses), statuses
