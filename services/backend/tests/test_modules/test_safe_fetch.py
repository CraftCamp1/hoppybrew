"""
Unit tests for the SSRF egress guard (utils/safe_fetch.py).

Covers the bypass vectors from issue #216: private IPs, loopback, link-local /
cloud-metadata addresses, disallowed ports/schemes, and redirects that try to
escape into the internal network. DNS and HTTP are mocked so no real network
traffic occurs.
"""

import socket

import pytest
import requests

from utils import safe_fetch
from utils.safe_fetch import safe_get, safe_head, BlockedURLError, EgressGuardAdapter


def _fake_getaddrinfo(ip):
    """Return a getaddrinfo stub that always resolves to ``ip``."""

    def _inner(host, port, *args, **kwargs):
        family = socket.AF_INET6 if ":" in ip else socket.AF_INET
        return [(family, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (ip, port))]

    return _inner


def _patch_send(monkeypatch, method, fn):
    """Stand in for the guarded transport: ``fn(url, **kwargs)`` answers."""

    def _send(m, url, **kwargs):
        assert m == method
        return fn(url, **kwargs)

    monkeypatch.setattr(safe_fetch, "_send", _send)


class _FakeResponse:
    def __init__(self, status_code=200, headers=None):
        self.status_code = status_code
        self.headers = headers or {}
        self.text = "ok"

    @property
    def is_redirect(self):
        return self.status_code in (301, 302, 303, 307, 308) and "Location" in self.headers

    @property
    def is_permanent_redirect(self):
        return self.status_code in (301, 308) and "Location" in self.headers


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",        # loopback
        "10.0.0.5",         # private
        "192.168.1.1",      # private (router)
        "172.16.0.1",       # private
        "169.254.169.254",  # link-local / cloud metadata
        "::1",              # IPv6 loopback
        "0.0.0.0",          # unspecified
    ],
)
def test_blocked_addresses_rejected(monkeypatch, ip):
    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _fake_getaddrinfo(ip))

    def _boom(*a, **k):  # pragma: no cover - must never be reached
        raise AssertionError("nothing should be sent to a blocked host")

    _patch_send(monkeypatch, "GET", _boom)

    with pytest.raises(BlockedURLError):
        safe_get(f"http://{ip}/", timeout=5)


def test_public_url_passes(monkeypatch):
    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _fake_getaddrinfo("93.184.216.34"))
    called = {}

    def _get(url, **kwargs):
        called["url"] = url
        assert kwargs.get("allow_redirects") is False
        return _FakeResponse(200)

    _patch_send(monkeypatch, "GET", _get)

    resp = safe_get("http://example.com/product", timeout=5)
    assert resp.status_code == 200
    assert called["url"] == "http://example.com/product"


def test_redirect_to_private_rejected(monkeypatch):
    # First resolve public, then a redirect points at a private host.
    resolutions = {"example.com": "93.184.216.34", "internal": "10.0.0.9"}

    def _getaddrinfo(host, port, *a, **k):
        ip = resolutions[host]
        return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (ip, port))]

    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _getaddrinfo)

    def _get(url, **kwargs):
        return _FakeResponse(302, headers={"Location": "http://internal/admin"})

    _patch_send(monkeypatch, "GET", _get)

    with pytest.raises(BlockedURLError):
        safe_get("http://example.com/", timeout=5)


def test_redirect_to_public_followed(monkeypatch):
    resolutions = {"a.example.com": "93.184.216.34", "b.example.com": "93.184.216.35"}

    def _getaddrinfo(host, port, *a, **k):
        return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (resolutions[host], port))]

    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _getaddrinfo)

    seq = iter([
        _FakeResponse(302, headers={"Location": "http://b.example.com/final"}),
        _FakeResponse(200),
    ])

    def _get(url, **kwargs):
        return next(seq)

    _patch_send(monkeypatch, "GET", _get)

    resp = safe_get("http://a.example.com/", timeout=5)
    assert resp.status_code == 200


def test_disallowed_scheme_rejected():
    with pytest.raises(BlockedURLError):
        safe_get("file:///etc/passwd", timeout=5)
    with pytest.raises(BlockedURLError):
        safe_get("gopher://127.0.0.1/", timeout=5)


def test_disallowed_port_rejected(monkeypatch):
    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _fake_getaddrinfo("93.184.216.34"))
    with pytest.raises(BlockedURLError):
        safe_get("http://example.com:8080/", timeout=5)


def test_unresolvable_host_rejected(monkeypatch):
    def _fail(*a, **k):
        raise socket.gaierror("nope")

    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _fail)
    with pytest.raises(BlockedURLError):
        safe_get("http://does-not-exist.invalid/", timeout=5)


def test_too_many_redirects(monkeypatch):
    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _fake_getaddrinfo("93.184.216.34"))

    def _get(url, **kwargs):
        return _FakeResponse(302, headers={"Location": "http://example.com/loop"})

    _patch_send(monkeypatch, "GET", _get)

    with pytest.raises(BlockedURLError):
        safe_get("http://example.com/", timeout=5, max_redirects=2)


def test_default_timeout_applied(monkeypatch):
    # A caller that forgets ``timeout`` still gets one: no fetch may hang a worker.
    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _fake_getaddrinfo("93.184.216.34"))
    seen = {}

    def _get(url, **kwargs):
        seen["timeout"] = kwargs.get("timeout")
        return _FakeResponse(200)

    _patch_send(monkeypatch, "GET", _get)

    safe_get("http://example.com/")
    assert seen["timeout"] == safe_fetch._DEFAULT_TIMEOUT


def test_safe_head_blocks_private_and_passes_public(monkeypatch):
    def _head(url, **kwargs):
        assert kwargs.get("allow_redirects") is False
        return _FakeResponse(200)

    _patch_send(monkeypatch, "HEAD", _head)

    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _fake_getaddrinfo("192.168.1.1"))
    with pytest.raises(BlockedURLError):
        safe_head("http://router.lan/favicon.ico", timeout=2)

    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _fake_getaddrinfo("93.184.216.34"))
    assert safe_head("http://example.com/favicon.ico", timeout=2).status_code == 200


def test_egress_guard_adapter_blocks_before_sending(monkeypatch):
    # A session with the adapter mounted refuses an internal target without
    # opening a connection: the parent adapter's send is never reached.
    import requests
    from requests.adapters import HTTPAdapter

    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _fake_getaddrinfo("169.254.169.254"))

    def _boom(*a, **k):  # pragma: no cover - must never be reached
        raise AssertionError("HTTPAdapter.send should not be called for a blocked host")

    monkeypatch.setattr(HTTPAdapter, "send", _boom)

    session = requests.Session()
    session.mount("http://", EgressGuardAdapter())
    with pytest.raises(BlockedURLError):
        session.get("http://metadata.example/latest/", timeout=2)


def test_supplier_scraper_with_an_internal_base_url_fetches_nothing(monkeypatch):
    # The scraper's base URL is a setting a brewer can change. Pointed into the
    # LAN, neither robots.txt nor a page is fetched: the catalogue scrapers'
    # polite fetcher goes through the egress guard and refuses.
    from requests.adapters import HTTPAdapter

    from Services.Scrapers.polite_fetcher import DisallowedByRobots, FetchError, PoliteFetcher

    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _fake_getaddrinfo("10.0.0.5"))

    def _boom(*a, **k):  # pragma: no cover - must never be reached
        raise AssertionError("an internal address must not be fetched")

    monkeypatch.setattr(HTTPAdapter, "send", _boom)

    fetcher = PoliteFetcher("http://nas.lan", delay_seconds=0, backoff=(), sleep=lambda s: None)
    with pytest.raises((DisallowedByRobots, FetchError)):
        fetcher.get("http://nas.lan/admin")


# ---------------------------------------------------------------------------
# DNS rebinding: the connection is pinned to the address that was checked.
#
# These go through the real requests/urllib3 stack. Name resolution is the
# patched ``socket.getaddrinfo`` and the socket is ``_open_socket``'s, so no
# traffic leaves the process: the fake socket is one end of a socketpair whose
# other end has the server's answer waiting.
# ---------------------------------------------------------------------------

PUBLIC_V4 = "93.184.216.34"
PUBLIC_V6 = "2606:2800:220:1:248:1893:25c8:1946"


def _entry(ip, port):
    family = socket.AF_INET6 if ":" in ip else socket.AF_INET
    return (family, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (ip, port))


class _Resolver:
    """A getaddrinfo that answers from a script, one answer per lookup.

    ``answers`` is a list of IP lists; the last one repeats. Every lookup is
    logged, so a test can tell which lookup was the connection's own.
    """

    def __init__(self, *answers):
        self.answers = [a if isinstance(a, list) else [a] for a in answers]
        self.lookups = []

    def __call__(self, host, port, *args, **kwargs):
        self.lookups.append(host)
        ips = self.answers[min(len(self.lookups), len(self.answers)) - 1]
        return [_entry(ip, port) for ip in ips]


class _FakeSocket:
    """A 'connected' socket: records where it was pointed, answers ``reply``."""

    def __init__(self, reply):
        self._ours, self._theirs = socket.socketpair()
        self._theirs.sendall(reply)
        self.connected_to = None

    def connect(self, sockaddr):
        self.connected_to = sockaddr

    def setsockopt(self, *args):
        pass  # TCP options mean nothing on a socketpair

    def received(self) -> bytes:
        self._theirs.settimeout(1)
        return self._theirs.recv(65536)

    def close(self):
        self._ours.close()

    def __getattr__(self, name):
        return getattr(self._ours, name)


class _Sockets:
    """``_open_socket`` stand-in: hands out fake sockets with canned replies."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.opened = []

    def __call__(self, family, socktype, proto):
        if not self.replies:  # pragma: no cover - a test failure path
            raise AssertionError("an unexpected connection was opened")
        sock = _FakeSocket(self.replies.pop(0))
        sock.family_asked = family
        self.opened.append(sock)
        return sock


OK_REPLY = b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\nConnection: close\r\n\r\nhello"


def _no_socket(*a, **k):  # pragma: no cover - must never be reached
    raise AssertionError("no socket may be opened for a blocked address")


class _StopTLS(Exception):
    """Raised from a stubbed TLS wrap: the test has seen what it needed."""


def test_rebinding_between_check_and_connect_is_refused(monkeypatch):
    # The early checks (safe_get's and the adapter's) see a public address;
    # the connection's own lookup is answered 127.0.0.1. Before the fix the
    # connection resolved the name again and connected there.
    resolver = _Resolver(PUBLIC_V4, PUBLIC_V4, "127.0.0.1")
    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", resolver)
    monkeypatch.setattr(safe_fetch, "_open_socket", _no_socket)

    with pytest.raises(BlockedURLError, match="127.0.0.1"):
        safe_get("http://rebind.example/", timeout=5)
    assert len(resolver.lookups) == 3


def test_rebinding_public_then_loopback_refused_by_the_scraper_session(monkeypatch):
    # The scrapers' session: first lookup public, the second 127.0.0.1.
    resolver = _Resolver(PUBLIC_V4, "127.0.0.1")
    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", resolver)
    monkeypatch.setattr(safe_fetch, "_open_socket", _no_socket)

    session = requests.Session()
    session.mount("http://", EgressGuardAdapter())
    with pytest.raises(BlockedURLError):
        session.get("http://rebind.example/", timeout=2)


def test_connection_check_stands_on_its_own(monkeypatch):
    # Without the early check, the connection still refuses: the pinning does
    # not rely on the pre-check having run.
    monkeypatch.setattr(safe_fetch, "_validate_url", lambda url: None)
    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _Resolver("169.254.169.254"))
    monkeypatch.setattr(safe_fetch, "_open_socket", _no_socket)

    with pytest.raises(BlockedURLError):
        safe_get("http://metadata.example/latest/meta-data/", timeout=5)


def test_one_internal_answer_among_public_ones_refuses_the_name(monkeypatch):
    # Policy: if any address a name resolves to is blocked, the URL is refused
    # (rather than connecting to the public one and hoping).
    monkeypatch.setattr(
        safe_fetch.socket, "getaddrinfo", _Resolver([PUBLIC_V4, "127.0.0.1"])
    )
    monkeypatch.setattr(safe_fetch, "_open_socket", _no_socket)

    with pytest.raises(BlockedURLError):
        safe_get("http://mixed.example/", timeout=5)


def test_public_fetch_connects_to_the_checked_address(monkeypatch):
    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _Resolver(PUBLIC_V4))
    sockets = _Sockets(OK_REPLY)
    monkeypatch.setattr(safe_fetch, "_open_socket", sockets)

    resp = safe_get("http://example.com/product", timeout=5)

    assert resp.status_code == 200
    assert resp.text == "hello"
    (sock,) = sockets.opened
    assert sock.connected_to == (PUBLIC_V4, 80)
    request = sock.received()
    assert request.startswith(b"GET /product HTTP/1.1\r\n")
    assert b"Host: example.com\r\n" in request


def test_public_ipv6_fetch_connects_to_the_checked_address(monkeypatch):
    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _Resolver(PUBLIC_V6))
    sockets = _Sockets(OK_REPLY)
    monkeypatch.setattr(safe_fetch, "_open_socket", sockets)

    assert safe_head("http://example.com/favicon.ico", timeout=5).status_code == 200
    (sock,) = sockets.opened
    assert sock.family_asked == socket.AF_INET6
    assert sock.connected_to == (PUBLIC_V6, 80)


def test_https_keeps_sni_and_hostname_check_for_the_original_host(monkeypatch):
    # The socket goes to the pinned IP, but TLS is told the URL's hostname:
    # SNI and certificate matching are for example.com, not for an IP.
    import ssl

    import urllib3.connection

    seen = {}

    def _wrap(*, sock, server_hostname, cert_reqs=None, **kwargs):
        seen["server_hostname"] = server_hostname
        seen["cert_reqs"] = cert_reqs
        seen["connected_to"] = sock.connected_to
        raise _StopTLS()

    monkeypatch.setattr(urllib3.connection, "_ssl_wrap_socket_and_match_hostname", _wrap)
    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _Resolver(PUBLIC_V4))
    monkeypatch.setattr(safe_fetch, "_open_socket", _Sockets(b""))

    with pytest.raises(_StopTLS):
        safe_get("https://example.com/", timeout=5)

    assert seen["connected_to"] == (PUBLIC_V4, 443)
    assert seen["server_hostname"] == "example.com"
    # requests verifies by default; the guard does not switch it off.
    assert seen["cert_reqs"] in ("CERT_REQUIRED", ssl.CERT_REQUIRED)


def test_redirect_to_private_host_refused_end_to_end(monkeypatch):
    resolutions = {"example.com": PUBLIC_V4, "internal.example": "10.0.0.9"}
    monkeypatch.setattr(
        safe_fetch.socket,
        "getaddrinfo",
        lambda host, port, *a, **k: [_entry(resolutions[host], port)],
    )
    redirect = (
        b"HTTP/1.1 302 Found\r\nLocation: http://internal.example/admin\r\n"
        b"Content-Length: 0\r\nConnection: close\r\n\r\n"
    )
    sockets = _Sockets(redirect)
    monkeypatch.setattr(safe_fetch, "_open_socket", sockets)

    with pytest.raises(BlockedURLError):
        safe_get("http://example.com/", timeout=5)
    assert len(sockets.opened) == 1  # only the public hop was connected


def test_scraper_session_redirect_to_private_host_refused(monkeypatch):
    # A session follows redirects itself; each hop goes through the adapter.
    resolutions = {"example.com": PUBLIC_V4, "internal.example": "192.168.1.1"}
    monkeypatch.setattr(
        safe_fetch.socket,
        "getaddrinfo",
        lambda host, port, *a, **k: [_entry(resolutions[host], port)],
    )
    redirect = (
        b"HTTP/1.1 301 Moved Permanently\r\nLocation: http://internal.example/\r\n"
        b"Content-Length: 0\r\nConnection: close\r\n\r\n"
    )
    sockets = _Sockets(redirect)
    monkeypatch.setattr(safe_fetch, "_open_socket", sockets)

    session = requests.Session()
    session.mount("http://", EgressGuardAdapter())
    with pytest.raises(BlockedURLError):
        session.get("http://example.com/", timeout=2)
    assert len(sockets.opened) == 1


def _set_proxy_env(monkeypatch):
    for var in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.setenv(var, "http://10.0.0.1:3128")
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)


def test_environment_and_explicit_proxies_are_not_used_for_http(monkeypatch):
    # A proxy resolves the target itself, out of the guard's sight. Guarded
    # fetches ignore HTTP(S)_PROXY / ALL_PROXY and an explicit ``proxies=``,
    # and connect directly to the checked address.
    _set_proxy_env(monkeypatch)
    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _Resolver(PUBLIC_V4))
    sockets = _Sockets(OK_REPLY)
    monkeypatch.setattr(safe_fetch, "_open_socket", sockets)

    resp = safe_get("http://example.com/x", timeout=5, proxies={"http": "http://10.0.0.1:3128"})

    assert resp.status_code == 200
    (sock,) = sockets.opened
    assert sock.connected_to == (PUBLIC_V4, 80)
    # origin-form request line: this went to the origin, not to a proxy
    assert sock.received().startswith(b"GET /x HTTP/1.1\r\n")


def test_environment_proxies_are_not_used_for_https(monkeypatch):
    import urllib3.connection

    _set_proxy_env(monkeypatch)
    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _Resolver(PUBLIC_V4))
    sockets = _Sockets(b"")
    monkeypatch.setattr(safe_fetch, "_open_socket", sockets)

    def _wrap(*, sock, **kwargs):
        raise _StopTLS()

    monkeypatch.setattr(urllib3.connection, "_ssl_wrap_socket_and_match_hostname", _wrap)

    with pytest.raises(_StopTLS):
        safe_get("https://example.com/x", timeout=5)
    (sock,) = sockets.opened
    # Straight to the origin: no CONNECT to the proxy came first.
    assert sock.connected_to == (PUBLIC_V4, 443)


def test_scraper_session_ignores_environment_proxies(monkeypatch):
    from Services.Scrapers.polite_fetcher import PoliteFetcher

    _set_proxy_env(monkeypatch)
    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _Resolver(PUBLIC_V4))
    robots = b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
    sockets = _Sockets(robots, OK_REPLY)
    monkeypatch.setattr(safe_fetch, "_open_socket", sockets)

    fetcher = PoliteFetcher("http://example.com", delay_seconds=0, backoff=(), sleep=lambda s: None)
    response = fetcher.get("http://example.com/page")

    assert response is not None and response.text == "hello"
    assert [s.connected_to for s in sockets.opened] == [(PUBLIC_V4, 80)] * 2


def test_connection_tries_the_next_checked_address_when_one_fails(monkeypatch):
    monkeypatch.setattr(
        safe_fetch.socket, "getaddrinfo", _Resolver([PUBLIC_V4, "93.184.216.35"])
    )
    sockets = _Sockets(b"", OK_REPLY)

    def _open(family, socktype, proto):
        sock = sockets(family, socktype, proto)
        if len(sockets.opened) == 1:
            def _refuse(sockaddr):
                raise ConnectionRefusedError("refused")
            sock.connect = _refuse
        return sock

    monkeypatch.setattr(safe_fetch, "_open_socket", _open)

    assert safe_get("http://example.com/", timeout=5).text == "hello"
    assert sockets.opened[1].connected_to == ("93.184.216.35", 80)


@pytest.mark.parametrize(
    "ip",
    [
        "::ffff:127.0.0.1",        # IPv4-mapped loopback
        "::ffff:10.0.0.1",         # IPv4-mapped private
        "::ffff:169.254.169.254",  # IPv4-mapped metadata
        "fe80::1",                 # IPv6 link-local
        "fc00::1",                 # IPv6 unique local
        "::",                      # IPv6 unspecified
        "ff02::1",                 # IPv6 multicast
        "64:ff9b::7f00:1",         # NAT64 of 127.0.0.1
        "64:ff9b::a9fe:a9fe",      # NAT64 of 169.254.169.254
        "2002:7f00:1::",           # 6to4 of 127.0.0.1
        "2002:c0a8:101::",         # 6to4 of 192.168.1.1
        "100.64.0.1",              # carrier-grade NAT / Tailscale
        "100.100.100.100",         # Tailscale MagicDNS
        "198.18.0.1",              # benchmarking range
        "224.0.0.1",               # IPv4 multicast
        "255.255.255.255",         # broadcast
    ],
)
def test_more_blocked_addresses_rejected_at_connect(monkeypatch, ip):
    monkeypatch.setattr(safe_fetch, "_validate_url", lambda url: None)
    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _Resolver(ip))
    monkeypatch.setattr(safe_fetch, "_open_socket", _no_socket)

    with pytest.raises(BlockedURLError):
        safe_get("http://target.example/", timeout=5)


@pytest.mark.parametrize("ip", [PUBLIC_V4, PUBLIC_V6, "1.1.1.1", "2606:4700:4700::1111"])
def test_public_addresses_allowed(ip):
    import ipaddress

    assert not safe_fetch._is_blocked_ip(ipaddress.ip_address(ip))
