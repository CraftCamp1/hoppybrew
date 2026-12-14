"""The video library sync (#560): what lands in the database, idempotence,
what happens to videos that leave YouTube, the quota it costs, the lease, and
when the nightly pass runs. All against the fake API; no network.
"""

from datetime import datetime, timedelta, timezone

import pytest

from Database.Models.video_library import (
    Video,
    VideoChannel,
    VideoLibraryConfig,
    VideoPlaylist,
    VideoPlaylistItem,
    VideoUserState,
)
from modules import video_library_sync as sync
from tests.fixtures.youtube_api import (
    CHANNEL_ID,
    david_heath,
    not_found_body,
    quota_exceeded_body,
    video_resource,
)

KEY = "AIzaSyFAKEfakeFAKEfakeFAKEfakeFAKE12345"
NOW = datetime(2026, 12, 11, 3, 0, tzinfo=timezone.utc)


@pytest.fixture
def db(db_session):
    db_session.add(VideoLibraryConfig(id=1, youtube_api_key=KEY, nightly_sync=True))
    db_session.commit()
    return db_session


def _sync(db, fake, now=NOW):
    assert sync.claim_sync(db, now)
    return sync.perform_sync(db, fetch=fake, now=now)


def _playlist_order(db, youtube_playlist_id):
    playlist = db.query(VideoPlaylist).filter_by(youtube_playlist_id=youtube_playlist_id).one()
    return [
        video.youtube_video_id
        for _, video in db.query(VideoPlaylistItem, Video)
        .join(Video, Video.id == VideoPlaylistItem.video_id)
        .filter(VideoPlaylistItem.playlist_id == playlist.id)
        .order_by(VideoPlaylistItem.position)
    ]


def test_first_sync_follows_david_heath_by_handle_and_stores_everything(db):
    fake = david_heath()
    config = _sync(db, fake)

    assert config.last_sync_status == "ok"
    channel = db.query(VideoChannel).one()
    assert channel.handle == "@DavidHeathHomebrew"
    assert channel.youtube_channel_id == CHANNEL_ID  # resolved, not hard-coded
    assert fake.calls[0]["params"]["forHandle"] == "@DavidHeathHomebrew"

    playlists = db.query(VideoPlaylist).order_by(VideoPlaylist.position).all()
    assert [p.title for p in playlists] == ["Mashing", "Fermentation"]
    # Playlist order, with the private entry left out.
    assert _playlist_order(db, "PLmash") == ["vidMash0001", "vidMash0002"]
    assert _playlist_order(db, "PLferm") == ["vidFerm0001", "vidFerm0002", "vidMash0001"]

    videos = {v.youtube_video_id: v for v in db.query(Video)}
    assert set(videos) == {"vidMash0001", "vidMash0002", "vidFerm0001", "vidFerm0002", "vidOther001"}
    mash = videos["vidMash0001"]
    assert mash.duration_seconds == 845
    assert mash.view_count == 52000
    assert mash.tags == ["mash", "water chemistry"]
    assert mash.tags_text == "mash\nwater chemistry"
    assert mash.published_at == datetime(2022, 3, 1, 17, 0, tzinfo=timezone.utc)
    assert mash.thumbnail_url == "https://i.ytimg.com/vi/vidMash0001/mqdefault.jpg"
    assert all(v.channel_id == channel.id for v in videos.values())
    assert config.last_sync_summary["new_videos"] == 5


def test_the_quota_is_one_unit_per_list_page_and_never_search(db):
    fake = david_heath()
    config = _sync(db, fake)
    # channel + playlists + 2 playlists' items + uploads + one videos batch
    assert fake.units == 6
    assert config.last_sync_summary["units"] == 6
    assert fake.count("search") == 0


def test_a_channel_of_800_videos_costs_about_a_hundred_units(db):
    fake = david_heath()
    fake.videos = {}
    fake.uploads = []
    fake.playlists = []
    fake.playlist_items = {}
    for n in range(800):
        vid = f"v{n:010d}"
        fake.videos[vid] = video_resource(vid, f"Video {n}")
        fake.uploads.append(vid)
    for p in range(40):
        fake.playlists.append({"id": f"PL{p:03d}", "title": f"Playlist {p}"})
        fake.playlist_items[f"PL{p:03d}"] = fake.uploads[p * 20:p * 20 + 37]
    config = _sync(db, fake)
    assert config.last_sync_status == "ok"
    # 1 channel + 1 playlists page + 40 playlists x 1 page + 16 uploads pages + 16 videos
    assert fake.units == 1 + 1 + 40 + 16 + 16
    assert db.query(Video).count() == 800


def test_a_second_sync_changes_nothing_and_creates_nothing(db):
    fake = david_heath()
    _sync(db, fake)
    before = {(v.youtube_video_id, v.id, v.title, v.is_available) for v in db.query(Video)}
    items_before = _playlist_order(db, "PLferm")

    config = _sync(db, fake, NOW + timedelta(days=1))
    assert config.last_sync_summary["new_videos"] == 0
    assert {(v.youtube_video_id, v.id, v.title, v.is_available) for v in db.query(Video)} == before
    assert _playlist_order(db, "PLferm") == items_before
    assert db.query(VideoPlaylist).count() == 2
    # The second sync looks the channel up by id, not by handle.
    assert "id" in [c for c in fake.calls if c["resource"] == "channels"][-1]["params"]


def test_new_videos_and_new_order_arrive_on_the_next_sync(db):
    fake = david_heath()
    _sync(db, fake)
    fake.videos["vidNew00001"] = video_resource("vidNew00001", "Brand new", published="2026-12-10T17:00:00Z")
    fake.uploads.insert(0, "vidNew00001")
    fake.playlist_items["PLmash"] = ["vidMash0002", "vidMash0001", "vidNew00001"]
    fake.videos["vidMash0002"]["snippet"]["title"] = "Step mashing (updated)"

    config = _sync(db, fake, NOW + timedelta(days=1))
    assert config.last_sync_summary["new_videos"] == 1
    assert _playlist_order(db, "PLmash") == ["vidMash0002", "vidMash0001", "vidNew00001"]
    assert db.query(Video).filter_by(youtube_video_id="vidMash0002").one().title == "Step mashing (updated)"


def test_a_video_gone_from_youtube_is_marked_and_keeps_the_users_notes(db):
    fake = david_heath()
    _sync(db, fake)
    video = db.query(Video).filter_by(youtube_video_id="vidFerm0002").one()
    db.add(
        VideoUserState(
            video_id=video.id,
            user_id=None,
            status="in_progress",
            position_seconds=300,
            notes="Try this",
            favourite=True,
            watch_later=False,
        )
    )
    db.commit()

    # Made private: still listed in the playlist, no longer served by videos.list.
    del fake.videos["vidFerm0002"]
    _sync(db, fake, NOW + timedelta(days=1))
    db.expire_all()
    video = db.query(Video).filter_by(youtube_video_id="vidFerm0002").one()
    assert (video.is_available, video.unavailable_reason) == (False, "unavailable")
    state = db.query(VideoUserState).one()
    assert (state.notes, state.position_seconds, state.favourite) == ("Try this", 300, True)


def test_a_video_taken_out_of_the_channel_is_marked_removed(db):
    fake = david_heath()
    _sync(db, fake)
    fake.uploads.remove("vidOther001")
    _sync(db, fake, NOW + timedelta(days=1))
    video = db.query(Video).filter_by(youtube_video_id="vidOther001").one()
    assert (video.is_available, video.unavailable_reason) == (False, "removed")


def test_a_video_that_comes_back_is_available_again(db):
    fake = david_heath()
    _sync(db, fake)
    saved = fake.videos.pop("vidFerm0002")
    _sync(db, fake, NOW + timedelta(days=1))
    fake.videos["vidFerm0002"] = saved
    _sync(db, fake, NOW + timedelta(days=2))
    video = db.query(Video).filter_by(youtube_video_id="vidFerm0002").one()
    assert (video.is_available, video.unavailable_reason) == (True, None)


def test_a_playlist_deleted_on_youtube_is_retired_with_its_items(db):
    fake = david_heath()
    _sync(db, fake)
    fake.playlists = [p for p in fake.playlists if p["id"] != "PLferm"]
    _sync(db, fake, NOW + timedelta(days=1))
    ferm = db.query(VideoPlaylist).filter_by(youtube_playlist_id="PLferm").one()
    assert ferm.is_available is False
    assert db.query(VideoPlaylistItem).filter_by(playlist_id=ferm.id).count() == 0
    # The videos themselves are still in the uploads, so still available.
    assert db.query(Video).filter_by(youtube_video_id="vidFerm0001").one().is_available


def test_an_unreadable_playlist_is_skipped_not_fatal(db):
    fake = david_heath()
    fake.errors_for["PLferm"] = (404, not_found_body("playlistNotFound"))
    config = _sync(db, fake)
    assert config.last_sync_status == "ok"
    assert [p.youtube_playlist_id for p in db.query(VideoPlaylist)] == ["PLmash"]


def test_quota_exceeded_fails_the_sync_with_a_sentence_and_keeps_old_data(db):
    fake = david_heath()
    _sync(db, fake)
    fake.error = (403, quota_exceeded_body())
    config = _sync(db, fake, NOW + timedelta(days=1))
    assert config.last_sync_status == "failed"
    assert "quota" in config.last_sync_detail
    assert db.query(Video).filter(Video.is_available.is_(True)).count() == 5


def test_no_key_fails_the_sync_clearly(db):
    db.get(VideoLibraryConfig, 1).youtube_api_key = None
    db.commit()
    config = _sync(db, david_heath())
    assert config.last_sync_status == "failed"
    assert "No YouTube Data API key" in config.last_sync_detail


def test_the_key_is_never_logged(db, caplog):
    with caplog.at_level("DEBUG"):
        _sync(db, david_heath())
    assert KEY not in caplog.text


# ---------------------------------------------------------------------------
# the lease
# ---------------------------------------------------------------------------


def test_only_one_sync_runs_at_a_time(db):
    assert sync.claim_sync(db, NOW) is True
    assert sync.claim_sync(db, NOW + timedelta(minutes=5)) is False


def test_a_stale_lease_is_taken_over(db):
    assert sync.claim_sync(db, NOW) is True
    assert sync.claim_sync(db, NOW + sync.LEASE + timedelta(seconds=1)) is True


def test_a_finished_sync_releases_the_lease(db):
    _sync(db, david_heath())
    assert sync.claim_sync(db, NOW + timedelta(minutes=1)) is True


# ---------------------------------------------------------------------------
# the nightly pass
# ---------------------------------------------------------------------------


def _config(**kw):
    values = dict(youtube_api_key=KEY, nightly_sync=True, last_sync_started_at=None)
    values.update(kw)
    return VideoLibraryConfig(**values)


@pytest.mark.parametrize(
    "now, last, due",
    [
        (datetime(2026, 12, 11, 1, 59, tzinfo=timezone.utc), None, False),  # before 02:00
        (datetime(2026, 12, 11, 2, 0, tzinfo=timezone.utc), None, True),
        (datetime(2026, 12, 11, 2, 15, tzinfo=timezone.utc), datetime(2026, 12, 10, 2, 5, tzinfo=timezone.utc), True),
        (datetime(2026, 12, 11, 2, 15, tzinfo=timezone.utc), datetime(2026, 12, 11, 2, 0, tzinfo=timezone.utc), False),
        # The server was down at 02:00: it catches up later that day.
        (datetime(2026, 12, 11, 14, 0, tzinfo=timezone.utc), datetime(2026, 12, 10, 2, 0, tzinfo=timezone.utc), True),
        # A "Sync now" at 10:00 counts for the day.
        (datetime(2026, 12, 11, 14, 0, tzinfo=timezone.utc), datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc), False),
    ],
)
def test_sync_due(now, last, due):
    assert sync.sync_due(now, _config(last_sync_started_at=last)) is due


def test_never_due_without_a_key_or_with_the_switch_off():
    now = datetime(2026, 12, 11, 3, 0, tzinfo=timezone.utc)
    assert sync.sync_due(now, _config(youtube_api_key=None)) is False
    assert sync.sync_due(now, _config(nightly_sync=False)) is False
    assert sync.sync_due(now, None) is False


def test_the_nightly_pass_syncs_when_due(db, monkeypatch):
    fake = david_heath()
    monkeypatch.setattr(sync, "http_get", fake)
    assert sync.run_nightly_once(NOW) is True
    db.expire_all()
    assert db.get(VideoLibraryConfig, 1).last_sync_status == "ok"
    # Same day: not again.
    assert sync.run_nightly_once(NOW + timedelta(hours=1)) is False
    assert fake.count("channels") == 1


def test_the_loop_is_not_started_under_testing():
    assert sync.start_watch() is None
