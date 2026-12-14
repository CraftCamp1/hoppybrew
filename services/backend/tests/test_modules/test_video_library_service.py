"""The video library service (#560): sections, search, filters, sorts, the
user's state and progress. Seeded through a real sync against the fake API.
"""

from datetime import date, datetime, timedelta, timezone

import pytest

from Database.Models.users import Users
from Database.Models.video_library import Video, VideoLibraryConfig, VideoPlaylist
from modules import video_library_service as service
from modules import video_library_sync as sync
from tests.fixtures.youtube_api import david_heath, video_resource

KEY = "AIzaSyFAKEfakeFAKEfakeFAKEfakeFAKE12345"
NOW = datetime(2026, 12, 11, 3, 0, tzinfo=timezone.utc)


@pytest.fixture
def db(db_session):
    db_session.add(VideoLibraryConfig(id=1, youtube_api_key=KEY, nightly_sync=True))
    db_session.commit()
    fake = david_heath()
    # A title with LIKE wildcards in it, to prove they are matched literally.
    fake.videos["vid100pct01"] = video_resource(
        "vid100pct01", "100% Brett_beer", duration="PT5M", published="2021-01-01T00:00:00Z", views=10
    )
    fake.uploads.append("vid100pct01")
    assert sync.claim_sync(db_session, NOW)
    sync.perform_sync(db_session, fetch=fake, now=NOW)
    return db_session


def _vid(db, youtube_id) -> int:
    return db.query(Video).filter_by(youtube_video_id=youtube_id).one().id


def _titles(db, user_id=None, **kw):
    rows, total = service.list_videos(db, user_id, service.VideoQuery(**kw))
    return [r["title"] for r in rows], total


def _playlist_id(db, youtube_id):
    return db.query(VideoPlaylist).filter_by(youtube_playlist_id=youtube_id).one().id


# ---------------------------------------------------------------------------
# sections
# ---------------------------------------------------------------------------


def test_sections_are_the_playlists_in_order_then_other_uploads(db):
    result = service.overview(db, None)
    sections = result["sections"]
    assert [s["title"] for s in sections] == ["Mashing", "Fermentation", "Other uploads"]
    mashing, ferm, other = sections
    assert (mashing["video_count"], mashing["total_seconds"]) == (2, 845 + 1320)
    assert (ferm["video_count"], ferm["total_seconds"]) == (3, 525 + 3723 + 845)
    assert other["key"].startswith("other-")
    assert other["video_count"] == 2  # vidOther001 and the 100% video
    assert result["configured"] is True
    assert result["total_videos"] == 6


def test_n_of_m_watched_is_per_user(db):
    ann = Users(username="ann", email="ann@example.test", hashed_password="x")
    db.add(ann)
    db.commit()
    service.update_state(db, _vid(db, "vidMash0001"), ann.id, {"status": "watched"})
    service.record_progress(db, _vid(db, "vidMash0002"), ann.id, 60)
    db.commit()

    mashing = service.overview(db, ann.id)["sections"][0]
    assert (mashing["watched_count"], mashing["in_progress_count"]) == (1, 1)
    # Nobody else's numbers move.
    assert service.overview(db, None)["sections"][0]["watched_count"] == 0


def test_continue_watching_is_in_progress_most_recent_first(db):
    a, b = _vid(db, "vidMash0001"), _vid(db, "vidFerm0001")
    service.record_progress(db, a, None, 30, now=NOW)
    service.record_progress(db, b, None, 30, now=NOW + timedelta(minutes=5))
    service.record_progress(db, _vid(db, "vidMash0002"), None, 1320, now=NOW)  # watched
    db.commit()
    row = service.overview(db, None)["continue_watching"]
    assert [v["id"] for v in row] == [b, a]


# ---------------------------------------------------------------------------
# search
# ---------------------------------------------------------------------------


def test_search_matches_title_description_and_tags(db):
    assert _titles(db, q="pressure")[0] == ["Pressure fermenting lager"]  # title
    assert _titles(db, q="adjusting")[0] == ["Mash pH explained"]  # description
    assert set(_titles(db, q="LAGER")[0]) == {"Pressure fermenting lager"}  # case
    assert set(_titles(db, q="water chemistry")[0]) == {"Mash pH explained"}  # tags, two words


def test_search_words_must_all_match(db):
    assert _titles(db, q="mash pilsner")[0] == ["Step mashing 100% Pilsner"]


def test_like_wildcards_in_the_search_are_literal(db):
    assert set(_titles(db, q="100%")[0]) == {"Step mashing 100% Pilsner", "100% Brett_beer"}
    # "_" would match any one character if it were not escaped.
    assert _titles(db, q="brett_beer")[0] == ["100% Brett_beer"]
    assert _titles(db, q="%")[1] == 3  # only the three that contain a real "%"
    assert _titles(db, q="_")[1] == 2  # "Brett_beer" and "cool_ish"


def test_escape_like():
    assert service.escape_like("50%_a\\b") == "50\\%\\_a\\\\b"


# ---------------------------------------------------------------------------
# filters
# ---------------------------------------------------------------------------


def test_section_filter_keeps_playlist_order(db):
    titles, total = _titles(db, section=str(_playlist_id(db, "PLferm")))
    assert titles == [
        "Fermentation temperature control",
        "Pressure fermenting lager",
        "Mash pH explained",
    ]
    assert total == 3


def test_other_uploads_section(db):
    other = service.overview(db, None)["sections"][-1]["key"]
    assert set(_titles(db, section=other)[0]) == {"Channel update and Q&A", "100% Brett_beer"}


def test_an_unknown_section_is_refused(db):
    with pytest.raises(service.InvalidFilter):
        _titles(db, section="mashing")


def test_status_filters(db):
    service.update_state(db, _vid(db, "vidMash0001"), None, {"status": "watched"})
    service.record_progress(db, _vid(db, "vidFerm0001"), None, 60)
    db.commit()
    assert _titles(db, status="watched")[0] == ["Mash pH explained"]
    assert _titles(db, status="in_progress")[0] == ["Fermentation temperature control"]
    assert _titles(db, status="unwatched")[1] == 4


def test_favourite_and_watch_later_filters(db):
    service.update_state(db, _vid(db, "vidFerm0002"), None, {"favourite": True})
    service.update_state(db, _vid(db, "vidOther001"), None, {"watch_later": True})
    db.commit()
    assert _titles(db, favourite=True)[0] == ["Pressure fermenting lager"]
    assert _titles(db, watch_later=True)[0] == ["Channel update and Q&A"]


@pytest.mark.parametrize(
    "band, expected",
    [
        ("short", {"Fermentation temperature control", "100% Brett_beer"}),
        ("medium", {"Mash pH explained"}),
        ("long", {"Step mashing 100% Pilsner"}),
        ("extra_long", {"Pressure fermenting lager", "Channel update and Q&A"}),
    ],
)
def test_duration_bands(db, band, expected):
    assert set(_titles(db, duration=band)[0]) == expected


def test_publish_date_range_is_inclusive(db):
    titles, _ = _titles(db, published_from=date(2022, 3, 1), published_to=date(2023, 2, 1), sort="oldest")
    assert titles == ["Mash pH explained", "Step mashing 100% Pilsner", "Fermentation temperature control"]


def test_bad_filter_values_are_refused(db):
    for kw in ({"status": "paused"}, {"duration": "huge"}, {"sort": "random"}):
        with pytest.raises(service.InvalidFilter):
            _titles(db, **kw)


def test_unavailable_videos_are_hidden_except_in_the_users_own_lists(db):
    vid = _vid(db, "vidOther001")
    service.update_state(db, vid, None, {"favourite": True})
    db.get(Video, vid).is_available = False
    db.commit()
    assert "Channel update and Q&A" not in _titles(db)[0]
    rows, _ = service.list_videos(db, None, service.VideoQuery(favourite=True))
    assert [(r["title"], r["is_available"]) for r in rows] == [("Channel update and Q&A", False)]


# ---------------------------------------------------------------------------
# sorts and pages
# ---------------------------------------------------------------------------


def test_sorts(db):
    assert _titles(db, sort="newest")[0][0] == "Channel update and Q&A"
    assert _titles(db, sort="oldest")[0][0] == "100% Brett_beer"
    assert _titles(db, sort="most_viewed")[0][0] == "Fermentation temperature control"
    assert _titles(db, sort="longest")[0][0] == "Pressure fermenting lager"
    assert _titles(db, sort="shortest")[0][0] == "100% Brett_beer"


def test_playlist_order_without_a_section_follows_the_page(db):
    titles, _ = _titles(db, sort="playlist")
    # Mashing in order, then Fermentation's not yet listed, then other uploads newest first.
    assert titles == [
        "Mash pH explained",
        "Step mashing 100% Pilsner",
        "Fermentation temperature control",
        "Pressure fermenting lager",
        "Channel update and Q&A",
        "100% Brett_beer",
    ]


def test_recently_watched_sort(db):
    service.record_progress(db, _vid(db, "vidMash0002"), None, 10, now=NOW)
    service.record_progress(db, _vid(db, "vidFerm0001"), None, 10, now=NOW + timedelta(hours=1))
    db.commit()
    assert _titles(db, sort="recently_watched")[0][:2] == [
        "Fermentation temperature control",
        "Step mashing 100% Pilsner",
    ]


def test_pages(db):
    first, total = _titles(db, sort="oldest", limit=4)
    second, _ = _titles(db, sort="oldest", skip=4, limit=4)
    assert total == 6
    assert len(first) == 4 and len(second) == 2
    assert not set(first) & set(second)


# ---------------------------------------------------------------------------
# one video, and the user's state
# ---------------------------------------------------------------------------


def test_detail_has_previous_and_next_in_the_playlist(db):
    ferm = _playlist_id(db, "PLferm")
    detail = service.video_detail(db, None, _vid(db, "vidFerm0002"), str(ferm))
    context = detail["playlist"]
    assert (context["title"], context["index"], context["size"]) == ("Fermentation", 1, 3)
    assert context["previous"]["title"] == "Fermentation temperature control"
    assert context["next"]["title"] == "Mash pH explained"
    assert detail["tags"] == ["fermentation", "lager"]


def test_detail_defaults_to_the_first_playlist(db):
    detail = service.video_detail(db, None, _vid(db, "vidMash0001"))
    assert detail["playlist"]["title"] == "Mashing"
    assert detail["playlist"]["previous"] is None
    assert [p["title"] for p in detail["playlists"]] == ["Mashing", "Fermentation"]
    other = service.video_detail(db, None, _vid(db, "vidMash0001"), str(_playlist_id(db, "PLferm")))
    assert other["playlist"]["next"] is None


def test_a_missing_video_is_not_found(db):
    with pytest.raises(service.VideoNotFound):
        service.video_detail(db, None, 99999)


def test_progress_marks_in_progress_then_watched_at_ninety_percent(db):
    vid = _vid(db, "vidMash0001")  # 845 s
    state = service.record_progress(db, vid, None, 400, now=NOW)
    assert (state["status"], state["position_seconds"]) == ("in_progress", 400)
    state = service.record_progress(db, vid, None, 760, now=NOW)  # 89.9 %
    assert state["status"] == "in_progress"
    state = service.record_progress(db, vid, None, 761, now=NOW)  # 90.06 %
    assert state["status"] == "watched"
    assert state["watched_at"] == NOW


def test_ended_counts_as_watched_and_watched_leaves_watch_later(db):
    vid = _vid(db, "vidFerm0002")
    service.update_state(db, vid, None, {"watch_later": True})
    state = service.record_progress(db, vid, None, 10, ended=True, now=NOW)
    assert state["status"] == "watched"
    assert state["watch_later"] is False


def test_rewatching_keeps_watched_but_moves_the_position(db):
    vid = _vid(db, "vidFerm0001")
    service.update_state(db, vid, None, {"status": "watched"}, now=NOW)
    state = service.record_progress(db, vid, None, 30, now=NOW + timedelta(days=1))
    assert (state["status"], state["position_seconds"], state["watched_at"]) == ("watched", 30, NOW)


def test_the_position_is_clamped_to_the_videos_duration(db):
    state = service.record_progress(db, _vid(db, "vid100pct01"), None, 9999)
    assert state["position_seconds"] == 300


def test_marking_unwatched_resets_the_position(db):
    vid = _vid(db, "vidMash0001")
    service.record_progress(db, vid, None, 800)
    state = service.update_state(db, vid, None, {"status": "unwatched"})
    assert (state["status"], state["position_seconds"], state["watched_at"]) == ("unwatched", 0, None)


def test_rating_notes_and_toggles(db):
    vid = _vid(db, "vidMash0001")
    state = service.update_state(db, vid, None, {"rating": 4, "notes": "  Use 5.4  ", "favourite": True})
    assert (state["rating"], state["notes"], state["favourite"]) == (4, "Use 5.4", True)
    state = service.update_state(db, vid, None, {"rating": None, "notes": ""})
    assert (state["rating"], state["notes"], state["favourite"]) == (None, None, True)


def test_one_state_row_per_video_for_the_anonymous_user(db):
    vid = _vid(db, "vidMash0001")
    for position in (10, 20, 30):
        service.record_progress(db, vid, None, position)
        db.commit()
    from Database.Models.video_library import VideoUserState

    assert db.query(VideoUserState).filter_by(video_id=vid).count() == 1


# ---------------------------------------------------------------------------
# admin settings
# ---------------------------------------------------------------------------


def test_mask_key_shows_only_the_last_four():
    assert service.mask_key(KEY) == "•" * 8 + "2345"
    assert service.mask_key(None) is None
    assert KEY[:-4] not in service.mask_key(KEY)


def test_a_malformed_key_is_refused_without_repeating_it(db):
    with pytest.raises(service.InvalidApiKey) as info:
        service.update_admin_settings(db, api_key="not a key at all!")
    assert "not a key" not in str(info.value)


def test_none_keeps_the_key_and_empty_clears_it(db):
    assert service.update_admin_settings(db, api_key=None)["has_api_key"] is True
    assert service.update_admin_settings(db, api_key="")["has_api_key"] is False


@pytest.mark.parametrize(
    "value",
    ["@BrewingTV", "BrewingTV", "https://www.youtube.com/@BrewingTV", "youtube.com/@BrewingTV/videos"],
)
def test_handles_are_normalised(value):
    assert service.normalise_handle(value) == "@BrewingTV"


def test_a_bad_handle_is_refused():
    with pytest.raises(service.InvalidHandle):
        service.normalise_handle("https://example.com/not-youtube")


def test_adding_a_followed_channel_twice_is_refused(db):
    with pytest.raises(service.DuplicateChannel):
        service.add_channel(db, "@davidheathhomebrew")
    added = service.add_channel(db, "@BrewingTV")
    assert added["handle"] == "@BrewingTV"
