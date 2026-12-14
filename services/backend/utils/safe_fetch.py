"""
SSRF egress guard for server-side URL fetches.

The supplier-product endpoints fetch arbitrary user-supplied URLs. Without a
guard, a user could point them at ``http://127.0.0.1``, ``169.254.169.254``
(cloud/link-local metadata), the router admin page, or other internal hosts and
read back reflected content — a content-reflecting SSRF that pivots inside the
home network.

``safe_get`` wraps a ``GET`` (and ``safe_head`` a ``HEAD``) with the following
protections:

1. Only ``http``/``https`` schemes and ports 80/443 are allowed.
2. The hostname is resolved and every resulting address is rejected unless it
   is a public (globally routable) unicast address: private, loopback,
   link-local, carrier-grade NAT (100.64/10, which includes Tailscale),
   reserved, multicast and unspecified addresses are all refused, and an IPv6
   address that embeds an IPv4 one (``::ffff:127.0.0.1``, 6to4, Teredo, NAT64
   ``64:ff9b::/96``) is judged by the IPv4 address inside it. If *any* address
   a name resolves to is refused, the whole URL is refused.
3. The connection is pinned to the addresses that were checked (DNS
   rebinding). The connection itself resolves the name once, checks every
   answer, and opens the socket to one of exactly those addresses; it never
   hands the name back to the system resolver. So a hostile DNS server that
   answers a public address to one lookup and ``127.0.0.1`` to the next
   cannot get a socket opened to the second. TLS is unaffected: SNI and the
   certificate hostname check still use the URL's hostname, because only the
   socket's destination is chosen here.
4. Redirects are followed manually and every hop is re-validated (and its
   connection pinned the same way), so a public URL cannot redirect into the
   internal network.
5. Proxies from the environment (``HTTP_PROXY``, ``HTTPS_PROXY``,
   ``ALL_PROXY``) are ignored: a proxy resolves the target itself, which would
   put both the check and the connection outside the guard. Guarded fetches
   always connect directly. (``trust_env`` is off for the same reason, so a
   ``.netrc`` is never sent to a user-chosen host.)
6. A request always has a timeout (``_DEFAULT_TIMEOUT`` when the caller gives
   none), so a target that never answers cannot hold a worker forever.

A blocked target raises :class:`BlockedURLError` (a ``ValueError``); callers map
this to a 4xx response.

The same rules apply to any ``requests.Session`` with
:class:`EgressGuardAdapter` mounted (the supplier scrapers).
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.exceptions import (
    ConnectTimeoutError,
    NameResolutionError,
    NewConnectionError,
)

_ALLOWED_SCHEMES = ("http", "https")
_ALLOWED_PORTS = {80, 443}
_DEFAULT_MAX_REDIRECTS = 5
_DEFAULT_TIMEOUT = 10

# The NAT64 well-known prefix: the last 32 bits are an IPv4 address.
_NAT64_PREFIX = ipaddress.ip_network("64:ff9b::/96")


class BlockedURLError(ValueError):
    """Raised when a URL is disallowed by the egress guard."""


def _embedded_ipv4(ip: ipaddress.IPv6Address):
    """The IPv4 address an IPv6 address carries inside it, if any."""
    if ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    if ip.sixtofour is not None:
        return ip.sixtofour
    if ip.teredo is not None:
        return ip.teredo[1]  # (server, client): the client is the one reached
    if ip in _NAT64_PREFIX:
        return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return None


def _is_blocked_ip(ip: ipaddress._BaseAddress) -> bool:
    if isinstance(ip, ipaddress.IPv6Address):
        inner = _embedded_ipv4(ip)
        if inner is not None and _is_blocked_ip(inner):
            return True
    return bool(
        not ip.is_global
        or ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def _check_address(ip_str: str) -> None:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError as exc:  # pragma: no cover - getaddrinfo returns valid IPs
        raise BlockedURLError(f"Invalid resolved address: {ip_str}") from exc
    if _is_blocked_ip(ip):
        raise BlockedURLError(f"URL resolves to blocked address: {ip_str}")


def _resolve_allowed(host: str, port: int) -> list:
    """Resolve ``host`` once and return its ``getaddrinfo`` entries.

    Raises :class:`BlockedURLError` if the name does not resolve or if *any*
    of its addresses is not allowed: a name that answers both a public and an
    internal address is refused outright rather than half-trusted.
    """
    try:
        infos = socket.getaddrinfo(
            host, port, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP
        )
    except socket.gaierror as exc:
        raise BlockedURLError(f"Could not resolve host: {host}") from exc
    if not infos:
        raise BlockedURLError(f"Could not resolve host: {host}")
    for info in infos:
        _check_address(info[4][0])
    return infos


def _validate_url(url: str) -> None:
    """Validate scheme/port and reject hosts that resolve to internal addresses.

    Raises :class:`BlockedURLError` if the URL must not be fetched. This is the
    early check before a request is sent; the connection repeats the
    resolution and check itself and connects only to what it checked.
    """
    parsed = urlparse(url)
    scheme = (parsed.scheme or "").lower()
    if scheme not in _ALLOWED_SCHEMES:
        raise BlockedURLError(f"URL scheme not allowed: {scheme or '(none)'}")

    host = parsed.hostname
    if not host:
        raise BlockedURLError("URL has no host")

    try:
        port = parsed.port if parsed.port is not None else (443 if scheme == "https" else 80)
    except ValueError as exc:
        raise BlockedURLError("URL port is not valid") from exc
    if port not in _ALLOWED_PORTS:
        raise BlockedURLError(f"URL port not allowed: {port}")

    _resolve_allowed(host, port)


def _open_socket(family, socktype, proto) -> socket.socket:
    """A new socket. Its own function so the tests can hand back a fake."""
    return socket.socket(family, socktype, proto)


def _connect_pinned(host, port, timeout, source_address=None, socket_options=None):
    """Open a TCP connection to ``host`` using only addresses that passed the check.

    The stand-in for ``urllib3.util.connection.create_connection``: the same
    loop over the resolved addresses, except that the name is resolved here
    exactly once, every answer is checked before any socket exists, and each
    socket connects to a checked address (an IP literal) so nothing resolves
    the name again behind the check's back.
    """
    if port not in _ALLOWED_PORTS:
        raise BlockedURLError(f"URL port not allowed: {port}")
    # urllib3 keeps an IPv6 literal in brackets for the Host header.
    host = host.strip("[]")
    infos = _resolve_allowed(host, port)

    last_error = None
    for family, socktype, proto, _canonname, sockaddr in infos:
        sock = None
        try:
            sock = _open_socket(family, socktype, proto)
            for option in socket_options or ():
                sock.setsockopt(*option)
            # urllib3 passes a sentinel (not a number) for "no timeout given";
            # create_connection leaves the socket's default in that case too.
            if timeout is None or isinstance(timeout, (int, float)):
                sock.settimeout(timeout)
            if source_address:
                sock.bind(source_address)
            sock.connect(sockaddr)
            return sock
        except OSError as exc:
            last_error = exc
            if sock is not None:
                sock.close()
    if last_error is not None:
        raise last_error
    raise OSError(f"Could not connect to {host}")  # pragma: no cover - infos is never empty


class _PinnedConnectionMixin:
    """Replaces urllib3's ``_new_conn`` with :func:`_connect_pinned`.

    Only how the socket is opened changes. ``self.host`` stays the URL's
    hostname, so ``HTTPSConnection.connect`` still sends it as SNI and checks
    the certificate against it.
    """

    def _new_conn(self) -> socket.socket:
        try:
            return _connect_pinned(
                self._dns_host,
                self.port,
                self.timeout,
                source_address=self.source_address,
                socket_options=self.socket_options,
            )
        except socket.gaierror as e:
            raise NameResolutionError(self.host, self, e) from e
        except socket.timeout as e:
            raise ConnectTimeoutError(
                self,
                f"Connection to {self.host} timed out. (connect timeout={self.timeout})",
            ) from e
        except OSError as e:
            raise NewConnectionError(
                self, f"Failed to establish a new connection: {e}"
            ) from e


class _PinnedHTTPConnection(_PinnedConnectionMixin, HTTPConnection):
    pass


class _PinnedHTTPSConnection(_PinnedConnectionMixin, HTTPSConnection):
    pass


class _PinnedHTTPConnectionPool(HTTPConnectionPool):
    ConnectionCls = _PinnedHTTPConnection


class _PinnedHTTPSConnectionPool(HTTPSConnectionPool):
    ConnectionCls = _PinnedHTTPSConnection


class EgressGuardAdapter(HTTPAdapter):
    """A ``requests`` transport adapter that checks every request it sends.

    Mounted on a ``requests.Session`` it applies the same rules as
    :func:`safe_get` to every request the session makes, each redirect hop
    included (a session sends every hop through its adapter): the URL is
    checked before sending, the connection is pinned to checked addresses,
    and proxies are never used. For code that needs a session of its own,
    such as the supplier scrapers with their retry policy.
    """

    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, **kwargs)
        self.poolmanager.pool_classes_by_scheme = {
            "http": _PinnedHTTPConnectionPool,
            "https": _PinnedHTTPSConnectionPool,
        }

    def proxy_manager_for(self, proxy, **proxy_kwargs):
        # send() never passes a proxy; refuse rather than connect unpinned
        # should anything reach this another way.
        raise BlockedURLError("Proxies are not used for guarded fetches")

    def send(self, request, stream=False, timeout=None, verify=True, cert=None, proxies=None):
        _validate_url(request.url)
        return super().send(
            request, stream=stream, timeout=timeout, verify=verify, cert=cert, proxies=None
        )


def guarded_session() -> requests.Session:
    """A ``requests.Session`` with the egress guard on every request.

    ``trust_env`` is off: no proxy, ``.netrc`` or CA-bundle settings from the
    environment.
    """
    session = requests.Session()
    session.trust_env = False
    adapter = EgressGuardAdapter()
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session


def _send(method: str, url: str, **kwargs) -> requests.Response:
    """Send one request through a guarded session (no redirects followed)."""
    session = guarded_session()
    if kwargs.get("stream"):
        # The caller reads the body later; the session stays open with it.
        return session.request(method, url, **kwargs)
    with session:
        return session.request(method, url, **kwargs)


def _fetch(method: str, url: str, max_redirects: int, kwargs: dict) -> requests.Response:
    kwargs["allow_redirects"] = False
    kwargs.pop("proxies", None)
    timeout = kwargs.pop("timeout", None) or _DEFAULT_TIMEOUT
    current = url
    for _ in range(max_redirects + 1):
        _validate_url(current)
        resp = _send(method, current, timeout=timeout, **kwargs)
        if resp.is_redirect or resp.is_permanent_redirect:
            location = resp.headers.get("Location")
            if not location:
                return resp
            current = urljoin(current, location)
            continue
        return resp
    raise BlockedURLError("Too many redirects")


def safe_get(url: str, *, max_redirects: int = _DEFAULT_MAX_REDIRECTS, **kwargs) -> requests.Response:
    """Fetch ``url`` with SSRF egress filtering and per-hop redirect validation.

    Accepts the same keyword arguments as ``requests.get`` (e.g. ``timeout``,
    ``headers``); ``allow_redirects`` is forced off and handled internally, and
    ``proxies`` is ignored. Raises :class:`BlockedURLError` for any disallowed
    target.
    """
    return _fetch("GET", url, max_redirects, kwargs)


def safe_head(url: str, *, max_redirects: int = _DEFAULT_MAX_REDIRECTS, **kwargs) -> requests.Response:
    """``safe_get`` for a HEAD request: same checks, same keyword arguments."""
    return _fetch("HEAD", url, max_redirects, kwargs)
