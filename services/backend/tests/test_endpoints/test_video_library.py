"""The video library endpoints (#560).

The YouTube API is the fake in ``tests/fixtures/youtube_api.py``, swapped in
for ``video_library_sync.http_get``; nothing here touches the network.
"""

from types import SimpleNamespace

import pytest

import config
from auth import get_password_hash
from Database.Models.users import UserRole, Users
from Database.Models.video_library import Video, VideoLibraryConfig
from modules import video_library_sync
from tests.fixtures.youtube_api import david_heath

KEY = "AIzaSyFAKEfakeFAKEfakeFAKEfakeFAKE12345"
PASSWORD = "pw12345678"


@pytest.fixture
def fake(monkeypatch):
    api = david_heath()
    monkeypatch.setattr(video_library_sync, "http_get", api)
    return api


@pytest.fixture
def synced(client, fake):
    """An admin stored a key and pressed Sync now (auth off: everyone may)."""
    resp = client.put("/video-library/admin/settings", json={"api_key": KEY})
    assert resp.status_code == 200, resp.text
    resp = client.post("/video-library/admin/sync")
    assert resp.status_code == 202, resp.text
    return client


def _vid(db_session, youtube_id) -> int:
    return db_session.query(Video).filter_by(youtube_video_id=youtube_id).one().id


# ---------------------------------------------------------------------------
# the key
# ---------------------------------------------------------------------------


def test_no_key_shows_an_unconfigured_library_and_sync_refuses_clearly(client):
    overview = client.get("/video-library").json()
    assert overview["configured"] is False
    assert overview["sections"] == []

    resp = client.post("/video-library/admin/sync")
    assert resp.status_code == 409
    assert "No YouTube Data API key is set" in resp.json()["detail"]


def test_the_key_is_never_returned(client, db_session):
    resp = client.put("/video-library/admin/settings", json={"api_key": f"  {KEY}  "})
    assert resp.status_code == 200
    body = resp.json()
    assert body["has_api_key"] is True
    assert body["api_key_hint"] == "•" * 8 + KEY[-4:]
    assert KEY not in resp.text

    for path in ("/video-library/admin/settings", "/video-library"):
        assert KEY not in client.get(path).text
    # Stored whole, trimmed.
    assert db_session.get(VideoLibraryConfig, 1).youtube_api_key == KEY


def test_a_refused_key_is_not_echoed(client):
    resp = client.put("/video-library/admin/settings", json={"api_key": "secret value!"})
    assert resp.status_code == 422
    assert "secret value" not in resp.text


def test_leaving_the_key_out_keeps_it_and_empty_clears_it(client):
    client.put("/video-library/admin/settings", json={"api_key": KEY})
    body = client.put("/video-library/admin/settings", json={"nightly_sync": False}).json()
    assert (body["has_api_key"], body["nightly_sync"]) == (True, False)
    assert client.put("/video-library/admin/settings", json={"api_key": ""}).json()["has_api_key"] is False


def test_unknown_settings_keys_are_refused(client):
    resp = client.put("/video-library/admin/settings", json={"apikey": KEY})
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# sync now
# ---------------------------------------------------------------------------


def test_sync_now_fills_the_library(synced, fake):
    settings = synced.get("/video-library/admin/settings").json()
    assert settings["sync"]["status"] == "ok"
    assert settings["last_sync_summary"]["units"] == fake.units
    assert settings["channels"][0]["handle"] == "@DavidHeathHomebrew"
    assert settings["channels"][0]["youtube_channel_id"] == "UCfakeDavidHeath0000000a"

    overview = synced.get("/video-library").json()
    assert [s["title"] for s in overview["sections"]] == ["Mashing", "Fermentation", "Other uploads"]
    assert overview["total_videos"] == 5
    assert overview["sync"]["status"] == "ok"


def test_a_second_sync_while_one_runs_is_refused(client, db_session, fake):
    client.put("/video-library/admin/settings", json={"api_key": KEY})
    assert video_library_sync.claim_sync(db_session)
    resp = client.post("/video-library/admin/sync")
    assert resp.status_code == 409
    assert "already running" in resp.json()["detail"]


def test_a_failed_sync_is_reported(client, fake):
    from tests.fixtures.youtube_api import bad_key_body

    fake.error = (400, bad_key_body())
    client.put("/video-library/admin/settings", json={"api_key": KEY})
    assert client.post("/video-library/admin/sync").status_code == 202
    sync = client.get("/video-library/admin/settings").json()["sync"]
    assert sync["status"] == "failed"
    assert "refused the API key" in sync["detail"]
    assert KEY not in sync["detail"]


def test_adding_a_channel_is_201_and_twice_is_409(client):
    resp = client.post("/video-library/admin/channels", json={"handle": "https://www.youtube.com/@BrewingTV"})
    assert resp.status_code == 201, resp.text
    assert resp.json()["handle"] == "@BrewingTV"
    assert client.post("/video-library/admin/channels", json={"handle": "@brewingtv"}).status_code == 409
    assert client.post("/video-library/admin/channels", json={"handle": "no spaces allowed"}).status_code == 422
    handles = [c["handle"] for c in client.get("/video-library/admin/settings").json()["channels"]]
    assert handles == ["@DavidHeathHomebrew", "@BrewingTV"]


# ---------------------------------------------------------------------------
# browsing
# ---------------------------------------------------------------------------


def test_list_pages_with_a_total_header(synced):
    resp = synced.get("/video-library/videos", params={"limit": 2, "sort": "newest"})
    assert resp.status_code == 200
    assert resp.headers["X-Total-Count"] == "5"
    assert [v["title"] for v in resp.json()] == ["Channel update and Q&A", "Pressure fermenting lager"]
    card = resp.json()[0]
    assert card["state"]["status"] == "unwatched"
    assert card["thumbnail_url"].startswith("https://i.ytimg.com/")


def test_search_and_filters_travel_as_query_parameters(synced):
    resp = synced.get("/video-library/videos", params={"q": "lager", "duration": "extra_long"})
    assert [v["title"] for v in resp.json()] == ["Pressure fermenting lager"]


@pytest.mark.parametrize(
    "params",
    [{"sort": "random"}, {"status": "paused"}, {"duration": "huge"}, {"section": "abc"}, {"limit": 500}],
)
def test_bad_query_values_are_422(synced, params):
    assert synced.get("/video-library/videos", params=params).status_code == 422


def test_video_page(synced, db_session):
    vid = _vid(db_session, "vidFerm0002")
    resp = synced.get(f"/video-library/videos/{vid}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["youtube_video_id"] == "vidFerm0002"
    assert body["playlist"]["previous"]["youtube_video_id"] == "vidFerm0001"
    assert body["playlist"]["next"]["youtube_video_id"] == "vidMash0001"
    assert synced.get("/video-library/videos/99999").status_code == 404


# ---------------------------------------------------------------------------
# the user's state
# ---------------------------------------------------------------------------


def test_progress_then_watched(synced, db_session):
    vid = _vid(db_session, "vidMash0001")
    resp = synced.post(f"/video-library/videos/{vid}/progress", json={"position_seconds": 120.4})
    assert resp.status_code == 200
    assert resp.json()["status"] == "in_progress"
    assert [v["id"] for v in synced.get("/video-library").json()["continue_watching"]] == [vid]

    resp = synced.post(f"/video-library/videos/{vid}/progress", json={"position_seconds": 800})
    assert resp.json()["status"] == "watched"
    assert synced.get("/video-library").json()["continue_watching"] == []


def test_patch_state(synced, db_session):
    vid = _vid(db_session, "vidMash0001")
    resp = synced.patch(
        f"/video-library/videos/{vid}/state",
        json={"favourite": True, "watch_later": True, "rating": 5, "notes": "pH 5.4"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["rating"] == 5
    overview = synced.get("/video-library").json()
    assert (overview["favourite_count"], overview["watch_later_count"]) == (1, 1)


@pytest.mark.parametrize(
    "body",
    [{"rating": 6}, {"rating": 0}, {"status": "in_progress"}, {"colour": "red"}, {"notes": "x" * 20001}],
)
def test_bad_state_is_422(synced, db_session, body):
    vid = _vid(db_session, "vidMash0001")
    assert synced.patch(f"/video-library/videos/{vid}/state", json=body).status_code == 422


def test_progress_on_a_missing_video_is_404(synced):
    assert synced.post("/video-library/videos/99999/progress", json={"position_seconds": 1}).status_code == 404


# ---------------------------------------------------------------------------
# with auth on: per-user state, viewers, admins
# ---------------------------------------------------------------------------


def _user(db_session, username, role):
    user = Users(
        username=username,
        email=f"{username}@example.com",
        hashed_password=get_password_hash(PASSWORD),
        role=role,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    return user


def _headers(client, username):
    resp = client.post("/auth/token", data={"username": username, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.fixture
def people(synced, db_session, monkeypatch):
    _user(db_session, "vera", UserRole.viewer)
    _user(db_session, "bo", UserRole.brewer)
    _user(db_session, "ada", UserRole.admin)
    headers = {name: _headers(synced, name) for name in ("vera", "bo", "ada")}
    monkeypatch.setattr(config.settings, "AUTH_ENABLED", True)
    return SimpleNamespace(client=synced, headers=headers)


def test_a_viewer_browses_and_keeps_their_own_state(people, db_session):
    vid = _vid(db_session, "vidMash0001")
    c, h = people.client, people.headers
    assert c.get("/video-library", headers=h["vera"]).status_code == 200
    resp = c.patch(f"/video-library/videos/{vid}/state", json={"favourite": True}, headers=h["vera"])
    assert resp.status_code == 200
    resp = c.post(f"/video-library/videos/{vid}/progress", json={"position_seconds": 100}, headers=h["vera"])
    assert resp.status_code == 200

    # Bo sees none of Vera's state.
    bo_view = c.get(f"/video-library/videos/{vid}", headers=h["bo"]).json()["state"]
    assert (bo_view["favourite"], bo_view["status"]) == (False, "unwatched")
    vera_view = c.get(f"/video-library/videos/{vid}", headers=h["vera"]).json()["state"]
    assert (vera_view["favourite"], vera_view["status"]) == (True, "in_progress")


@pytest.mark.parametrize("who", ["vera", "bo"])
def test_only_an_admin_reaches_the_settings_and_sync(people, who):
    c, h = people.client, people.headers
    assert c.get("/video-library/admin/settings", headers=h[who]).status_code == 403
    assert c.post("/video-library/admin/sync", headers=h[who]).status_code == 403
    assert c.put("/video-library/admin/settings", json={"api_key": ""}, headers=h[who]).status_code == 403


def test_an_admin_reaches_them(people):
    c, h = people.client, people.headers
    body = c.get("/video-library/admin/settings", headers=h["ada"]).json()
    assert body["has_api_key"] is True
    assert KEY not in str(body)


def test_without_a_token_the_library_is_closed(people):
    assert people.client.get("/video-library").status_code == 401
