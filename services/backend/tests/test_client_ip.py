"""The client's address and scheme behind proxies (#574, utils/client_ip.py).

Proxy headers count only when the TCP peer is a trusted proxy; from anybody
else they are whatever the client chose to write.
"""

import logging

from starlette.datastructures import Headers

from utils.client_ip import (
    forwarded_https,
    is_trusted,
    parse_networks,
    resolve_client_ip,
)

# loopback, Docker's default pool, and a LAN proxy at 192.0.2.225
TRUSTED = parse_networks("127.0.0.0/8,::1,172.16.0.0/12,192.0.2.225")


def _ip(peer, **headers):
    return resolve_client_ip(
        peer, Headers({k.replace("_", "-"): v for k, v in headers.items()}), TRUSTED
    )


def _https(peer, scheme="http", **headers):
    return forwarded_https(
        peer, scheme, Headers({k.replace("_", "-"): v for k, v in headers.items()}), TRUSTED
    )


def test_default_networks_parse():
    networks = parse_networks("127.0.0.0/8,::1,172.16.0.0/12")
    assert is_trusted("127.0.0.1", networks)
    assert is_trusted("::1", networks)
    assert is_trusted("172.17.0.1", networks)
    assert is_trusted("172.31.255.254", networks)
    assert not is_trusted("192.0.2.10", networks)
    assert not is_trusted("10.0.0.1", networks)
    assert not is_trusted("testclient", networks)
    assert not is_trusted("", networks)


def test_a_bad_entry_is_skipped_not_fatal(caplog):
    with caplog.at_level(logging.ERROR):
        networks = parse_networks("127.0.0.1, not-an-ip ,10.0.0.0/8")
    assert len(networks) == 2
    assert "not-an-ip" in caplog.text


def test_ipv4_mapped_ipv6_peer_is_matched_as_ipv4():
    assert is_trusted("::ffff:127.0.0.1", TRUSTED)


def test_untrusted_peer_headers_are_ignored():
    assert _ip("192.0.2.50", cf_connecting_ip="203.0.113.7") == "192.0.2.50"
    assert _ip("192.0.2.50", x_forwarded_for="203.0.113.7") == "192.0.2.50"


def test_untrusted_peer_with_cloudflare_header_is_warned_about_once(caplog):
    with caplog.at_level(logging.WARNING):
        _ip("192.0.2.200", cf_connecting_ip="203.0.113.7")
        _ip("192.0.2.200", cf_connecting_ip="203.0.113.8")
    assert caplog.text.count("TRUSTED_PROXIES") == 1


def test_trusted_peer_cloudflare_header_wins():
    assert (
        _ip("192.0.2.225", cf_connecting_ip="203.0.113.7", x_forwarded_for="1.2.3.4")
        == "203.0.113.7"
    )
    assert _ip("172.18.0.5", cf_connecting_ip="2001:db8::7") == "2001:db8::7"


def test_trusted_peer_garbage_cloudflare_header_falls_through():
    assert _ip("127.0.0.1", cf_connecting_ip="not an ip") == "127.0.0.1"
    assert (
        _ip("127.0.0.1", cf_connecting_ip="nope", x_forwarded_for="203.0.113.9")
        == "203.0.113.9"
    )


def test_xff_is_read_from_the_right_skipping_trusted_hops():
    # client forged "6.6.6.6"; Traefik appended the real client, then a
    # Docker-network hop appended the proxy's address.
    assert (
        _ip("127.0.0.1", x_forwarded_for="6.6.6.6, 203.0.113.9, 172.18.0.3")
        == "203.0.113.9"
    )


def test_xff_all_trusted_falls_back_to_the_peer():
    assert _ip("127.0.0.1", x_forwarded_for="172.18.0.3, 127.0.0.1") == "127.0.0.1"


def test_xff_garbage_stops_the_walk():
    assert _ip("127.0.0.1", x_forwarded_for="203.0.113.9, garbage") == "127.0.0.1"


def test_no_peer_is_unknown():
    assert _ip(None) == "unknown"


def test_https_from_the_socket_itself():
    assert _https("192.0.2.1", scheme="https")


def test_https_headers_from_an_untrusted_peer_are_ignored():
    assert not _https("192.0.2.1", x_forwarded_proto="https")
    assert not _https("192.0.2.1", cf_visitor='{"scheme":"https"}')


def test_cf_visitor_beats_x_forwarded_proto():
    """Traefik rewrites X-Forwarded-Proto to its own plain-HTTP hop; the
    Cloudflare header still says what the browser used."""
    assert _https(
        "192.0.2.225", cf_visitor='{"scheme":"https"}', x_forwarded_proto="http"
    )
    assert not _https(
        "192.0.2.225", cf_visitor='{"scheme":"http"}', x_forwarded_proto="https"
    )


def test_x_forwarded_proto_first_hop_counts():
    assert _https("127.0.0.1", x_forwarded_proto="https, http")
    assert not _https("127.0.0.1", x_forwarded_proto="http")
    assert not _https("127.0.0.1")


def test_malformed_cf_visitor_falls_back_to_x_forwarded_proto():
    assert _https("127.0.0.1", cf_visitor="{oops", x_forwarded_proto="https")
    assert not _https("127.0.0.1", cf_visitor="[]")
