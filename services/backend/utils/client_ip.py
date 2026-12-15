"""Who is on the other end of a request, and did it arrive over HTTPS (#574).

HoppyBrew often runs behind proxies (for example Cloudflare -> cloudflared ->
a reverse proxy -> the app), so the TCP peer is usually a proxy, not the browser. The proxies say who the
browser was in headers -- ``CF-Connecting-IP``, ``X-Forwarded-For`` -- and how
it connected -- ``CF-Visitor``, ``X-Forwarded-Proto``. Anybody can send those
headers, though: a LAN client talking to port 3010 directly can claim to be any
address it likes. So they are believed only when the TCP peer is one of the
configured trusted proxies (``settings.TRUSTED_PROXIES``); from anybody else
the socket peer is the answer.

Used by the sign-in throttle and the slowapi limiter (the client's bucket) and
by the security-headers middleware (HSTS only over HTTPS).
"""

from __future__ import annotations

import ipaddress
import json
import threading
from typing import Iterable, Optional, Sequence, Union

from config import settings
from logger_config import get_logger

logger = get_logger(__name__)

Network = Union[ipaddress.IPv4Network, ipaddress.IPv6Network]


def parse_networks(raw: Union[str, Iterable[str]]) -> tuple:
    """``"127.0.0.0/8, ::1"`` -> networks. A bad entry is logged and skipped."""
    items = raw.split(",") if isinstance(raw, str) else raw
    networks = []
    for item in items:
        item = item.strip()
        if not item:
            continue
        try:
            networks.append(ipaddress.ip_network(item, strict=False))
        except ValueError:
            logger.error("TRUSTED_PROXIES: %r is not an address or network; ignored", item)
    return tuple(networks)


_trusted: tuple = parse_networks(settings.TRUSTED_PROXIES)


def trusted_networks() -> tuple:
    return _trusted


def set_trusted_networks(raw: Union[str, Iterable[str]]) -> None:
    """Replace the trusted proxy list (tests)."""
    global _trusted
    _trusted = parse_networks(raw)


def _parse_ip(value: Optional[str]):
    if not value:
        return None
    value = value.strip()
    # "[2001:db8::1]:443" / "203.0.113.7:51234" as some proxies write them.
    if value.startswith("[") and "]" in value:
        end = value.index("]")
        value = value[1:end]
    elif value.count(":") == 1 and "." in value:
        value = value.split(":", 1)[0]
    try:
        return ipaddress.ip_address(value)
    except ValueError:
        return None


def is_trusted(address: Optional[str], networks: Optional[Sequence[Network]] = None) -> bool:
    ip = _parse_ip(address)
    if ip is None:
        return False
    if getattr(ip, "ipv4_mapped", None) is not None:
        ip = ip.ipv4_mapped
    return any(ip in net for net in (trusted_networks() if networks is None else networks))


# Peers we have already warned about, so a misconfigured proxy is one log line
# per address rather than one per request. Bounded: the warning is a hint.
_warned_peers: set = set()
_warned_lock = threading.Lock()


def _warn_untrusted_forwarder(peer: str) -> None:
    with _warned_lock:
        if peer in _warned_peers or len(_warned_peers) >= 32:
            return
        _warned_peers.add(peer)
    logger.warning(
        "A request from %s carried CF-Connecting-IP, which is ignored because %s "
        "is not in TRUSTED_PROXIES. If %s is your reverse proxy, add it there; "
        "until then every client behind it shares one rate-limit bucket.",
        peer,
        peer,
        peer,
    )


def _header(headers, name: str) -> str:
    value = headers.get(name)
    return value.strip() if value else ""


def resolve_client_ip(peer: Optional[str], headers, networks=None) -> str:
    """The client's address, given the TCP peer and the request headers.

    1. The peer is not a trusted proxy: the peer, whatever the headers say.
    2. ``CF-Connecting-IP`` (Cloudflare sets it at the edge and replaces any
       value the client sent), when it parses as an address.
    3. ``X-Forwarded-For``, read from the right: every proxy *appends* the
       address it received the request from, so the rightmost entry that is not
       itself a trusted proxy is the first one nobody we trust vouched for. The
       leftmost entry is whatever the client chose to write (#321).
    4. Otherwise the peer.
    """
    peer = (peer or "").strip()
    if not is_trusted(peer, networks):
        if headers.get("cf-connecting-ip") and peer:
            _warn_untrusted_forwarder(peer)
        return peer or "unknown"

    cf_ip = _parse_ip(_header(headers, "cf-connecting-ip"))
    if cf_ip is not None:
        return str(cf_ip)

    xff = _header(headers, "x-forwarded-for")
    if xff:
        for hop in reversed([h for h in xff.split(",") if h.strip()]):
            ip = _parse_ip(hop)
            if ip is None:
                # Garbage in the chain: stop rather than trust what is left of it.
                break
            if not is_trusted(str(ip), networks):
                return str(ip)
    return peer


def client_ip(request) -> str:
    """The client's address for a Starlette ``Request``."""
    peer = request.client.host if request.client else ""
    return resolve_client_ip(peer, request.headers)


def forwarded_https(peer: Optional[str], scheme: str, headers, networks=None) -> bool:
    """Did the browser reach us over HTTPS?

    ``scheme`` is the ASGI scope's: ``https`` when uvicorn terminated TLS
    itself (or rewrote it from a trusted loopback proxy). Behind a trusted
    proxy, Cloudflare's ``CF-Visitor`` (``{"scheme":"https"}``) is preferred to
    ``X-Forwarded-Proto``: a proxy between Cloudflare and us (Traefik) rewrites
    the latter to describe its *own* hop, which is plain HTTP, but passes the
    former through.
    """
    if scheme == "https":
        return True
    if not is_trusted(peer, networks):
        return False
    visitor = _header(headers, "cf-visitor")
    if visitor:
        try:
            parsed = json.loads(visitor)
        except ValueError:
            parsed = None
        if isinstance(parsed, dict) and isinstance(parsed.get("scheme"), str):
            return parsed["scheme"].lower() == "https"
    proto = _header(headers, "x-forwarded-proto")
    if proto:
        # The first entry is the hop nearest the browser.
        return proto.split(",")[0].strip().lower() == "https"
    return False
