"""The ntfy publisher: what it sends, and that it never leaks or raises.

``requests.post`` is mocked throughout; nothing here touches a network.
"""

import logging
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import requests

from modules import ntfy_notify

TOKEN = "tk_secrettokenvalue1234567890"


def _settings(**overrides):
    values = dict(
        enabled=True,
        server_url="https://ntfy.example.org",
        topic="hoppybrew",
        access_token=TOKEN,
        app_url="https://brew.example.org",
        events=None,
    )
    values.update(overrides)
    return SimpleNamespace(**values)


def _response(status):
    return SimpleNamespace(status_code=status)


# --- what is sent -------------------------------------------------------------


def test_publish_posts_to_server_slash_topic_with_ntfy_headers():
    with patch.object(ntfy_notify.requests, "post", return_value=_response(200)) as post:
        ok, detail = ntfy_notify.publish(
            _settings(),
            title="Mash complete",
            message="Lift the basket",
            priority=4,
            tags=("alarm_clock",),
            click="https://brew.example.org/batches/34",
        )

    assert (ok, detail) == (True, "sent")
    args, kwargs = post.call_args
    assert args[0] == "https://ntfy.example.org/hoppybrew"
    assert kwargs["data"] == b"Lift the basket"
    assert kwargs["headers"] == {
        "Title": "Mash complete",
        "Priority": "4",
        "Tags": "alarm_clock",
        "Click": "https://brew.example.org/batches/34",
        "Authorization": f"Bearer {TOKEN}",
    }
    assert kwargs["timeout"] == (3, 5)
    assert kwargs["allow_redirects"] is False


def test_no_token_means_no_authorization_header():
    """ntfy.sh with an unguessable topic needs no token."""
    with patch.object(ntfy_notify.requests, "post", return_value=_response(200)) as post:
        ntfy_notify.publish(_settings(access_token=None), title="t", message="m")
    assert "Authorization" not in post.call_args.kwargs["headers"]


def test_non_ascii_title_is_rfc2047_encoded():
    """Header values are Latin-1 on the wire; ntfy decodes encoded-words."""
    with patch.object(ntfy_notify.requests, "post", return_value=_response(200)) as post:
        ntfy_notify.publish(_settings(), title="Boil — add Magnum 13.1 %", message="m")
    title = post.call_args.kwargs["headers"]["Title"]
    assert title.startswith("=?UTF-8?B?") and title.endswith("?=")
    title.encode("latin-1")  # must not raise


# --- failures never raise and never leak ----------------------------------


@pytest.mark.parametrize(
    "exc",
    [
        requests.ConnectTimeout("to https://x/hoppybrew " + TOKEN),
        requests.ConnectionError(),
        ValueError(),
    ],
)
def test_failures_are_reported_by_class_not_message(exc, caplog):
    caplog.set_level(logging.DEBUG)
    with patch.object(ntfy_notify.requests, "post", side_effect=exc):
        ok, detail = ntfy_notify.publish(_settings(), title="t", message="m")
    assert ok is False
    assert detail == type(exc).__name__
    assert TOKEN not in caplog.text
    assert "hoppybrew" not in caplog.text  # the topic is a secret on ntfy.sh


def test_403_says_what_to_check():
    with patch.object(ntfy_notify.requests, "post", return_value=_response(403)):
        ok, detail = ntfy_notify.publish(_settings(), title="t", message="m")
    assert ok is False
    assert detail.startswith("HTTP 403")
    assert "token" in detail


def test_success_log_has_host_but_no_token_or_topic(caplog):
    caplog.set_level(logging.DEBUG)
    with patch.object(ntfy_notify.requests, "post", return_value=_response(200)):
        ntfy_notify.publish(_settings(), title="t", message="m")
    assert TOKEN not in caplog.text
    assert "hoppybrew" not in caplog.text


def test_unconfigured_settings_make_no_call():
    with patch.object(ntfy_notify.requests, "post") as post:
        ok, detail = ntfy_notify.publish(_settings(topic=None), title="t", message="m")
    assert (ok, detail) == (False, "not configured")
    post.assert_not_called()


# --- events -------------------------------------------------------------------


@pytest.mark.parametrize(
    "key,event",
    [
        ("mash:complete", ntfy_notify.MASH_COMPLETE),
        ("mash:sparge-heat", ntfy_notify.SPARGE_HEAT),
        ("boil:complete", ntfy_notify.BOIL_COMPLETE),
        ("boil:hop-11-60", ntfy_notify.BOIL_ADDITION),
        ("boil:", None),
        ("mash:step-2", None),
        ("whatever", None),
    ],
)
def test_alarm_keys_map_to_events(key, event):
    assert ntfy_notify.event_for_alarm(key) == event


def test_event_enabled_defaults_on_once_switched_on():
    event = ntfy_notify.BOIL_ADDITION
    assert ntfy_notify.event_enabled(_settings(), event)
    assert not ntfy_notify.event_enabled(_settings(events={event: False}), event)
    assert not ntfy_notify.event_enabled(_settings(enabled=False), event)
    assert not ntfy_notify.event_enabled(_settings(server_url=None), event)
    assert not ntfy_notify.event_enabled(None, event)


# --- validation ---------------------------------------------------------------


def test_server_url_is_normalised():
    assert (
        ntfy_notify.validate_server_url(" HTTPS://Ntfy.Example.org/ ")
        == "https://ntfy.example.org"
    )
    assert (
        ntfy_notify.validate_server_url("http://192.168.1.20:8090")
        == "http://192.168.1.20:8090"
    )


@pytest.mark.parametrize(
    "bad",
    [
        "ftp://ntfy.example.org",
        "ntfy.example.org",
        "https://user:pass@ntfy.example.org",
        "https://ntfy.example.org/?auth=abc",
        "https://ntfy.example.org/#x",
        "",
    ],
)
def test_bad_server_urls_are_refused(bad):
    with pytest.raises(ValueError):
        ntfy_notify.validate_server_url(bad)


@pytest.mark.parametrize("bad", ["", "has space", "a/b", "x" * 65, "ünï"])
def test_bad_topics_are_refused(bad):
    with pytest.raises(ValueError):
        ntfy_notify.validate_topic(bad)
