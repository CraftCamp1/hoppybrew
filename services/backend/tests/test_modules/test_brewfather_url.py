"""The Brewfather URL allowlist and mask.

The allowlist is the only thing standing between "a field in a form" and "this
server will POST to any address on the brewer's network", so the refusals are
tested as carefully as the acceptances.
"""

import pytest

from utils.brewfather import mask_brewfather_url, validate_brewfather_url

GOOD = "http://log.brewfather.net/ispindel?id=JgOXLRAVuBZa3b"


# --- what is accepted ------------------------------------------------------


def test_the_url_brewfather_gives_you_is_accepted():
    assert validate_brewfather_url(GOOD) == GOOD


def test_https_is_accepted():
    url = "https://log.brewfather.net/ispindel?id=JgOXLRAVuBZa3b"
    assert validate_brewfather_url(url) == url


def test_spelling_differences_normalise_to_one_destination():
    """A trailing slash, an upper-case host and stray spaces are the same URL.

    Without this, two devices could hold two spellings of one destination and
    the UI would show them as different.
    """
    variants = [
        "  http://log.brewfather.net/ispindel?id=JgOXLRAVuBZa3b  ",
        "http://LOG.BREWFATHER.NET/ispindel?id=JgOXLRAVuBZa3b",
        "http://log.brewfather.net/ispindel/?id=JgOXLRAVuBZa3b",
    ]
    assert {validate_brewfather_url(v) for v in variants} == {GOOD}


def test_blank_means_off_rather_than_invalid():
    """Clearing the field is how the brewer turns forwarding off."""
    assert validate_brewfather_url(None) is None
    assert validate_brewfather_url("") is None
    assert validate_brewfather_url("   ") is None


# --- what is refused -------------------------------------------------------


@pytest.mark.parametrize(
    "url, because",
    [
        # The reason the allowlist exists: an entered URL must not be able to
        # aim this server at the LAN, at cloud metadata, or at itself.
        ("http://192.168.1.20:8000/ispindel?id=x", "another host"),
        ("http://127.0.0.1/ispindel?id=x", "localhost"),
        ("http://169.254.169.254/ispindel?id=x", "metadata address"),
        ("http://log.brewfather.net.evil.example/ispindel?id=x", "suffix trick"),
        ("http://evil.example/log.brewfather.net/ispindel?id=x", "path trick"),
        ("file:///etc/passwd", "not http"),
        ("ftp://log.brewfather.net/ispindel?id=x", "not http"),
        # The realistic mistakes.
        ("http://log.brewfather.net/stream?id=x", "custom stream, wrong fields"),
        ("https://web.brewfather.app/tabs/devices", "the dashboard, not the log"),
        ("http://log.brewfather.net/ispindel", "no id"),
        ("http://log.brewfather.net/ispindel?id=", "empty id"),
        ("http://log.brewfather.net:8080/ispindel?id=x", "a port"),
        ("log.brewfather.net/ispindel?id=x", "no scheme"),
    ],
)
def test_refused(url, because):
    with pytest.raises(ValueError):
        validate_brewfather_url(url)


def test_the_refusal_says_what_to_do_about_the_custom_stream():
    """The one refusal a brewer is most likely to hit deserves a real message."""
    with pytest.raises(ValueError) as caught:
        validate_brewfather_url("http://log.brewfather.net/stream?id=x")
    assert "/ispindel" in str(caught.value)
    assert "Custom Stream" in str(caught.value)


# --- the mask --------------------------------------------------------------


def test_the_mask_shows_the_destination_and_four_characters_of_the_id():
    assert mask_brewfather_url(GOOD) == "log.brewfather.net/ispindel?id=...Za3b"


def test_the_mask_keeps_the_id_unreadable():
    """The whole point: what is shown is recognisable and unusable."""
    masked = mask_brewfather_url(GOOD)
    assert "JgOXLRAVuBZa3b" not in masked
    assert "JgOXLRAVuBZa" not in masked


def test_a_short_id_is_still_masked_rather_than_shown():
    masked = mask_brewfather_url("http://log.brewfather.net/ispindel?id=ab")
    assert masked == "log.brewfather.net/ispindel?id=...ab"


def test_nothing_configured_masks_to_nothing():
    assert mask_brewfather_url(None) is None
    assert mask_brewfather_url("") is None
