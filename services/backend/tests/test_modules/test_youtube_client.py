"""The YouTube Data API client (#560): parsing, paging, errors, and the key.

The fake API in ``tests/fixtures/youtube_api.py`` answers in the documented
shapes; no test here touches the network.
"""

from datetime import datetime, timezone

import pytest
import requests

from modules import youtube_client as yt
from tests.fixtures.youtube_api import (
    CHANNEL_ID,
    HANDLE,
    UPLOADS_ID,
    FakeResponse,
    bad_key_body,
    david_heath,
    quota_exceeded_body,
    video_resource,
)

KEY = "AIzaSyFAKEfakeFAKEfakeFAKEfakeFAKE12345"


@pytest.mark.parametrize(
    "value, seconds",
    [
        ("PT15M33S", 933),
        ("PT1H2M3S", 3723),
        ("PT45S", 45),
        ("PT2H", 7200),
        ("P1DT1S", 86401),
        ("P0D", 0),
        ("PT1.5S", 2),
        ("", None),
        (None, None),
        ("15:33", None),
    ],
)
def test_parse_duration(value, seconds):
    assert yt.parse_duration(value) == seconds


def test_parse_timestamp_is_aware_utc():
    assert yt.parse_timestamp("2021-03-04T17:00:11Z") == datetime(
        2021, 3, 4, 17, 0, 11, tzinfo=timezone.utc
    )
    assert yt.parse_timestamp("not a date") is None


def test_pick_thumbnail_prefers_the_16_by_9_medium():
    assert yt.pick_thumbnail(
        {"default": {"url": "d"}, "medium": {"url": "m"}, "high": {"url": "h"}}
    ) == "m"
    assert yt.pick_thumbnail({"default": {"url": "d"}}) == "d"
    assert yt.pick_thumbnail(None) is None


def test_the_key_travels_in_a_header_and_never_in_the_url():
    fake = david_heath()
    client = yt.YouTubeClient(api_key=KEY, fetch=fake)
    client.channel(handle=HANDLE)
    call = fake.calls[0]
    assert call["headers"]["X-Goog-Api-Key"] == KEY
    assert KEY not in call["url"]
    assert KEY not in repr(call["params"])
    # A timeout, and no redirect is followed with the key attached.
    assert call["timeout"] == yt.TIMEOUT
    assert call["max_redirects"] == 0


def test_channel_by_handle_reads_the_uploads_playlist():
    client = yt.YouTubeClient(api_key=KEY, fetch=david_heath())
    info = client.channel(handle="DavidHeathHomebrew")
    assert info.youtube_channel_id == CHANNEL_ID
    assert info.uploads_playlist_id == UPLOADS_ID
    assert info.title == "David Heath Homebrew"
    assert client.units == 1


def test_an_unknown_handle_is_channel_not_found():
    client = yt.YouTubeClient(api_key=KEY, fetch=david_heath())
    with pytest.raises(yt.YouTubeChannelNotFound):
        client.channel(handle="@nobody-here")


def test_playlist_items_page_through_in_order():
    fake = david_heath()
    fake.uploads = [f"vid{n:08d}" for n in range(120)]
    client = yt.YouTubeClient(api_key=KEY, fetch=fake)
    ids = client.playlist_video_ids(UPLOADS_ID)
    assert ids == fake.uploads
    assert fake.count("playlistItems") == 3  # 50 + 50 + 20
    assert all(c["params"]["maxResults"] == 50 for c in fake.calls)


def test_videos_are_fetched_fifty_ids_at_a_time():
    fake = david_heath()
    for n in range(120):
        vid = f"bulk{n:07d}"
        fake.videos[vid] = video_resource(vid, f"Video {n}")
    client = yt.YouTubeClient(api_key=KEY, fetch=fake)
    found = client.videos([f"bulk{n:07d}" for n in range(120)] + ["missing0001"])
    assert len(found) == 120
    assert fake.count("videos") == 3
    video = found["bulk0000000"]
    assert video.duration_seconds == 750
    assert video.view_count == 1000
    assert video.thumbnail_url.endswith("/mqdefault.jpg")


def test_a_video_without_tags_has_an_empty_list():
    fake = david_heath()
    client = yt.YouTubeClient(api_key=KEY, fetch=fake)
    assert client.videos(["vidOther001"])["vidOther001"].tags == []


def test_quota_exceeded_is_its_own_error():
    fake = david_heath()
    fake.error = (403, quota_exceeded_body())
    client = yt.YouTubeClient(api_key=KEY, fetch=fake)
    with pytest.raises(yt.YouTubeQuotaExceeded) as info:
        client.playlists(CHANNEL_ID)
    assert "quota" in str(info.value)


def test_a_bad_key_is_a_key_error_that_does_not_repeat_the_key():
    fake = david_heath()
    fake.error = (400, bad_key_body())
    client = yt.YouTubeClient(api_key=KEY, fetch=fake)
    with pytest.raises(yt.YouTubeKeyRejected) as info:
        client.channel(handle=HANDLE)
    assert KEY not in str(info.value)


def test_a_network_failure_names_only_its_type():
    def broken(url, **kwargs):
        raise requests.ConnectionError(f"failed to connect to {url}")

    client = yt.YouTubeClient(api_key=KEY, fetch=broken)
    with pytest.raises(yt.YouTubeError) as info:
        client.channel(handle=HANDLE)
    assert str(info.value) == "The YouTube API could not be reached (ConnectionError)."


def test_a_non_json_error_page_is_a_plain_youtube_error():
    client = yt.YouTubeClient(api_key=KEY, fetch=lambda url, **kw: FakeResponse(502, None))
    with pytest.raises(yt.YouTubeError) as info:
        client.playlists(CHANNEL_ID)
    assert "502" in str(info.value)


def test_a_vanished_playlist_is_playlist_unavailable():
    client = yt.YouTubeClient(api_key=KEY, fetch=david_heath())
    with pytest.raises(yt.YouTubePlaylistUnavailable):
        client.playlist_video_ids("PLgone")
