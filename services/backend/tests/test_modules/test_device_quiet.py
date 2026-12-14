"""A hydrometer on a batch that stops reporting is reported once per silence."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest

import Database.Models as models
from Database.Models.notifications import NotificationSettings
from modules import device_quiet, ntfy_notify

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)


@pytest.fixture()
def post():
    with patch.object(
        ntfy_notify.requests, "post", return_value=SimpleNamespace(status_code=200)
    ) as mocked:
        yield mocked


@pytest.fixture()
def ntfy_on(db_session):
    row = NotificationSettings(
        user_id=None,
        enabled=True,
        server_url="https://ntfy.example.org",
        topic="hoppybrew",
        access_token="tk_x",
        app_url="https://brew.example.org",
    )
    db_session.add(row)
    db_session.commit()
    return row


def _device(db_session, batch_id, last_seen, interval=None, name="iSpindel 1"):
    device = models.Device(
        name=name, device_type="ispindel", batch_id=batch_id, last_seen_at=last_seen
    )
    db_session.add(device)
    db_session.commit()
    if interval is not None:
        db_session.add(
            models.FermentationReadings(
                batch_id=batch_id,
                device_id=device.id,
                timestamp=last_seen,
                gravity=1.050,
                raw={"interval": interval},
            )
        )
        db_session.commit()
    return device


def test_threshold_is_three_intervals_or_an_hour():
    assert device_quiet.quiet_after(900) == timedelta(minutes=45)
    assert device_quiet.quiet_after(None) == timedelta(minutes=60)
    assert device_quiet.quiet_after(60) == timedelta(minutes=10)  # floor


def test_a_device_reporting_on_time_is_left_alone(
    client, db_session, sample_batch, ntfy_on, post
):
    _device(db_session, sample_batch["id"], NOW - timedelta(minutes=40), interval=900)
    assert device_quiet.check_quiet_devices(db_session, NOW) == []
    post.assert_not_called()


def test_a_quiet_device_is_reported_once(
    client, db_session, sample_batch, ntfy_on, post
):
    device = _device(
        db_session, sample_batch["id"], NOW - timedelta(minutes=50), interval=900
    )

    first = device_quiet.check_quiet_devices(db_session, NOW)
    second = device_quiet.check_quiet_devices(db_session, NOW + timedelta(minutes=5))

    assert len(first) == 1 and second == []
    assert post.call_count == 1
    headers = post.call_args.kwargs["headers"]
    assert headers["Title"] == "iSpindel 1 stopped reporting"
    assert headers["Click"] == f"https://brew.example.org/batches/{sample_batch['id']}"
    assert "50 min" in post.call_args.kwargs["data"].decode()

    # It reports again, then goes quiet again: a new silence, a new message.
    device.last_seen_at = NOW + timedelta(minutes=10)
    db_session.commit()
    later = NOW + timedelta(minutes=30)
    assert device_quiet.check_quiet_devices(db_session, later) == []
    much_later = NOW + timedelta(minutes=80)
    assert len(device_quiet.check_quiet_devices(db_session, much_later)) == 1
    assert post.call_count == 2


def test_unknown_interval_waits_an_hour(
    client, db_session, sample_batch, ntfy_on, post
):
    _device(db_session, sample_batch["id"], NOW - timedelta(minutes=50))
    assert device_quiet.check_quiet_devices(db_session, NOW) == []
    later = NOW + timedelta(minutes=15)
    assert len(device_quiet.check_quiet_devices(db_session, later)) == 1


def test_nothing_without_ntfy(client, db_session, sample_batch, post):
    _device(db_session, sample_batch["id"], NOW - timedelta(hours=5), interval=900)
    assert device_quiet.check_quiet_devices(db_session, NOW) == []
    post.assert_not_called()


def test_event_toggle_off(client, db_session, sample_batch, ntfy_on, post):
    ntfy_on.events = {"device_quiet": False}
    db_session.commit()
    _device(db_session, sample_batch["id"], NOW - timedelta(hours=5), interval=900)
    assert device_quiet.check_quiet_devices(db_session, NOW) == []
    post.assert_not_called()


def test_finished_batches_and_unassigned_devices_are_ignored(
    client, db_session, sample_batch, ntfy_on, post
):
    _device(db_session, None, NOW - timedelta(hours=5), name="spare")
    batch = db_session.get(models.Batches, sample_batch["id"])
    batch.status = "complete"
    db_session.commit()
    _device(db_session, batch.id, NOW - timedelta(hours=5), interval=900)
    assert device_quiet.check_quiet_devices(db_session, NOW) == []
    post.assert_not_called()


def test_naive_timestamps_from_sqlite_are_utc(
    client, db_session, sample_batch, ntfy_on, post
):
    naive = (NOW - timedelta(hours=2)).replace(tzinfo=None)
    _device(db_session, sample_batch["id"], naive)
    assert len(device_quiet.check_quiet_devices(db_session, NOW)) == 1


def test_the_watch_is_not_started_under_testing():
    assert device_quiet.start_watch() is None
