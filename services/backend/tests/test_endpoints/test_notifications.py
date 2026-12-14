"""Notification settings API and the brew-day alarm relay.

The token is write-only; the relay sends each (batch, alarm key) once.
``requests.post`` is mocked: no test reaches a network.
"""

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from Database.Models.notifications import NotificationLog, NotificationSettings
from modules import ntfy_notify

TOKEN = "tk_writeonlytoken0987654321"


@pytest.fixture()
def post():
    with patch.object(
        ntfy_notify.requests, "post", return_value=SimpleNamespace(status_code=200)
    ) as mocked:
        yield mocked


def _configure(client, **extra):
    body = {
        "enabled": True,
        "server_url": "https://ntfy.example.org/",
        "topic": "hoppybrew",
        "access_token": TOKEN,
        "app_url": "https://brew.example.org",
    }
    body.update(extra)
    resp = client.put("/notifications/settings", json=body)
    assert resp.status_code == 200, resp.text
    return resp


# --- settings -----------------------------------------------------------------


def test_defaults_without_a_row(client):
    resp = client.get("/notifications/settings")
    assert resp.status_code == 200
    data = resp.json()
    assert data["enabled"] is False
    assert data["has_token"] is False
    assert data["server_url"] is None
    assert set(data["events"]) == ntfy_notify.EVENT_KEYS
    assert all(data["events"].values())
    assert data["available_events"][0]["key"] == "mash_complete"


def test_the_token_is_never_returned(client):
    put = _configure(client)
    get = client.get("/notifications/settings")
    for resp in (put, get):
        assert TOKEN not in resp.text
        assert "access_token" not in resp.json()
        assert resp.json()["has_token"] is True
    assert get.json()["server_url"] == "https://ntfy.example.org"


def test_omitted_token_is_kept_and_empty_string_clears_it(client, db_session):
    _configure(client)
    resp = client.put("/notifications/settings", json={"topic": "other"})
    assert resp.json()["has_token"] is True
    assert resp.json()["topic"] == "other"

    resp = client.put("/notifications/settings", json={"access_token": ""})
    assert resp.json()["has_token"] is False
    row = db_session.query(NotificationSettings).one()
    assert row.access_token is None


def test_one_row_for_the_anonymous_install(client, db_session):
    _configure(client)
    _configure(client, topic="again")
    assert db_session.query(NotificationSettings).count() == 1


def test_cannot_enable_without_server_and_topic(client, db_session):
    resp = client.put("/notifications/settings", json={"enabled": True})
    assert resp.status_code == 422
    assert db_session.query(NotificationSettings).count() == 0


@pytest.mark.parametrize(
    "body",
    [
        {"server_url": "ftp://x"},
        {"server_url": "https://u:p@ntfy.example.org"},
        {"topic": "has space"},
        {"events": {"not_an_event": True}},
    ],
)
def test_bad_settings_are_refused(client, body):
    assert client.put("/notifications/settings", json=body).status_code == 422


def test_event_toggles_merge(client):
    _configure(client)
    resp = client.put(
        "/notifications/settings", json={"events": {"boil_addition": False}}
    )
    assert resp.json()["events"]["boil_addition"] is False
    assert resp.json()["events"]["mash_complete"] is True


def test_also_served_under_api_prefix(client):
    assert client.get("/notifications/settings").status_code == 200


# --- test button --------------------------------------------------------------


def test_test_button_needs_server_and_topic(client, post):
    assert client.post("/notifications/test").status_code == 400
    post.assert_not_called()


def test_test_button_sends_and_records(client, post):
    _configure(client, enabled=False)
    resp = client.post("/notifications/test")
    assert resp.json() == {"sent": True, "detail": "sent"}
    assert post.call_args.args[0] == "https://ntfy.example.org/hoppybrew"
    assert post.call_args.kwargs["headers"]["Authorization"] == f"Bearer {TOKEN}"
    settings = client.get("/notifications/settings").json()
    assert settings["last_status"] == "ok"


# --- alarm relay --------------------------------------------------------------


ALARM = {"key": "boil:hop-11-60", "title": "Boil: add Magnum", "body": "38 g at 60 min"}


def test_relay_sends_once_per_batch_and_key(client, post, sample_batch, db_session):
    _configure(client)
    url = f"/batches/{sample_batch['id']}/notifications/alarm"

    first = client.post(url, json=ALARM)
    second = client.post(url, json=ALARM)

    assert first.json() == {"sent": True, "detail": "sent"}
    assert second.json() == {"sent": False, "detail": "duplicate"}
    assert post.call_count == 1
    headers = post.call_args.kwargs["headers"]
    assert headers["Title"] == "Boil: add Magnum"
    assert headers["Click"] == f"https://brew.example.org/batches/{sample_batch['id']}"
    assert headers["Priority"] == "4"
    assert "Test Batch IPA" in post.call_args.kwargs["data"].decode()
    log = db_session.query(NotificationLog).one()
    assert log.status == "sent"
    assert log.event == "boil_addition"


def test_relay_a_different_key_is_a_different_alarm(client, post, sample_batch):
    _configure(client)
    url = f"/batches/{sample_batch['id']}/notifications/alarm"
    client.post(url, json=ALARM)
    client.post(url, json={**ALARM, "key": "boil:complete", "title": "Boil complete"})
    assert post.call_count == 2


def test_relay_a_restarted_timer_is_told_again(client, post, sample_batch):
    """Resetting a timer re-arms its alarms in the browser; ``run`` follows."""
    _configure(client)
    url = f"/batches/{sample_batch['id']}/notifications/alarm"
    run1 = {**ALARM, "run": "2026-12-06T14:30:00.000Z"}
    run2 = {**ALARM, "run": "2026-12-06T15:05:00.000Z"}
    assert client.post(url, json=run1).json()["sent"] is True
    assert client.post(url, json=run1).json()["detail"] == "duplicate"
    assert client.post(url, json=run2).json()["sent"] is True
    assert post.call_count == 2


def test_relay_without_settings_does_nothing(client, post, sample_batch):
    resp = client.post(
        f"/batches/{sample_batch['id']}/notifications/alarm", json=ALARM
    )
    assert resp.json() == {"sent": False, "detail": "disabled"}
    post.assert_not_called()


def test_relay_respects_the_event_toggle(client, post, sample_batch):
    _configure(client, events={"boil_addition": False})
    resp = client.post(
        f"/batches/{sample_batch['id']}/notifications/alarm", json=ALARM
    )
    assert resp.json()["detail"] == "disabled"
    post.assert_not_called()


def test_relay_ignores_unknown_alarm_keys(client, post, sample_batch):
    _configure(client)
    resp = client.post(
        f"/batches/{sample_batch['id']}/notifications/alarm",
        json={"key": "mash:step-2", "title": "x"},
    )
    assert resp.json()["detail"] == "unknown alarm"
    post.assert_not_called()


def test_relay_unknown_batch_is_404(client, post):
    _configure(client)
    resp = client.post("/batches/999999/notifications/alarm", json=ALARM)
    assert resp.status_code == 404
    post.assert_not_called()


def test_relay_failure_is_reported_not_raised(client, sample_batch):
    _configure(client)
    with patch.object(ntfy_notify.requests, "post", side_effect=OSError("boom")):
        resp = client.post(
            f"/batches/{sample_batch['id']}/notifications/alarm", json=ALARM
        )
    assert resp.status_code == 200
    assert resp.json() == {"sent": False, "detail": "OSError"}
