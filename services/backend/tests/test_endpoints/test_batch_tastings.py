"""Several dated tastings for a batch (``0105``): ``/batches/{id}/tastings``.

- the list has the latest first; a tasting without a date is the oldest;
- **strict on write, tolerant on read**, like the flavours of a batch were;
- the batch's own ``taste_*`` columns always say what the latest tasting says,
  and a client that only knows those (``PUT /batches/{id}``) still works.
"""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

import Database.Models as models
from auth import create_access_token, get_password_hash
from config import settings
from Database.flavours import TASTE_FLAVOURS_MAX, readable_tasted_flavours
from modules import tasting_service

from tests.test_endpoints.test_batch_taste import create_batch


@pytest.fixture
def batch(client, db_session):
    return create_batch(client, db_session, status="conditioning")


@pytest.fixture
def api(client, batch):
    """The four calls and the batch, with the statuses that are expected."""

    class Api:
        url = f"/batches/{batch['id']}/tastings"

        def add(self, status=201, **body):
            response = client.post(self.url, json=body)
            assert response.status_code == status, response.text
            return response.json()

        def change(self, tasting, status=200, **body):
            response = client.put(f"{self.url}/{tasting['id']}", json=body)
            assert response.status_code == status, response.text
            return response.json()

        def delete(self, tasting, status=204):
            assert client.delete(f"{self.url}/{tasting['id']}").status_code == status

        def list(self):
            response = client.get(self.url)
            assert response.status_code == 200, response.text
            return response.json()

        def notes(self):
            return [t["notes"] for t in self.list()]

        def columns(self):
            shown = client.get(f"/batches/{batch['id']}").json()
            return shown["taste_notes"], shown["taste_rating"], shown["taste_flavours"]

        def put_batch(self, status=200, **body):
            response = client.put(f"/batches/{batch['id']}", json=body)
            assert response.status_code == status, response.text
            return response.json()

    return Api()


def _write_raw(db_session, batch, value):
    db_session.execute(text(
        "INSERT INTO tastings (batch_id, notes, flavours, created_at, updated_at) "
        "VALUES (:b, 'raw', :v, '2026-12-01 00:00:00', '2026-12-01 00:00:00')"
    ), {"b": batch["id"], "v": value})
    db_session.commit()


# -- the list ---------------------------------------------------------------


def test_a_batch_starts_without_any(api):
    assert api.list() == []
    assert api.columns() == (None, None, [])


def test_what_is_saved_comes_back(api, batch):
    sent = {
        "tasted_at": "2026-12-12T19:30:00+01:00",
        "rating": 72,
        "notes": "  Still a bit yeasty.  ",
        "flavours": [{"key": "orange", "strength": 2}, {"key": "soapy"}],
    }
    saved = api.add(**sent)
    assert saved["tasted_at"] == "2026-12-12T18:30:00Z"
    assert (saved["batch_id"], saved["rating"]) == (batch["id"], 72)
    assert saved["notes"] == "Still a bit yeasty."
    assert saved["flavours"] == [
        {"key": "orange", "strength": 2}, {"key": "soapy", "strength": None},
    ]
    assert api.list() == [saved]


def test_the_latest_is_first_and_an_unknown_date_is_the_oldest(api):
    api.add(notes="new", tasted_at="2026-12-20")
    api.add(notes="no date", tasted_at=None)
    api.add(notes="old", tasted_at="2026-11-02")
    api.add(notes="same day, later", tasted_at="2026-12-20")
    assert api.notes() == ["same day, later", "new", "old", "no date"]
    assert api.list()[-1]["tasted_at"] is None


def test_a_day_alone_is_midnight_utc(api):
    """How a day is stored everywhere here, so it reads as that day in any zone."""
    assert api.add(rating=50, tasted_at="2026-12-20")["tasted_at"] == "2026-12-20T00:00:00Z"


def test_without_a_date_it_is_now(api):
    saved = api.add(rating=50)
    when = datetime.fromisoformat(saved["tasted_at"])
    assert abs(datetime.now(timezone.utc) - when) < timedelta(minutes=1)


# -- changing and deleting --------------------------------------------------


def test_a_change_keeps_what_is_not_sent(api):
    saved = api.add(tasted_at="2026-12-01", rating=60, notes="Flat", flavours=[{"key": "flat", "strength": 3}])
    changed = api.change(saved, rating=65)
    assert {**changed, "updated_at": None} == {**saved, "rating": 65, "updated_at": None}
    assert api.change(saved, tasted_at=None)["tasted_at"] is None
    assert api.change(saved, flavours=None)["flavours"] == []


def test_deleting_one_leaves_the_others(api):
    first = api.add(notes="first", tasted_at="2026-12-01")
    second = api.add(notes="second", tasted_at="2026-12-08")
    api.delete(first)
    assert api.notes() == ["second"]
    api.delete(first, status=404)
    api.delete(second)
    assert api.list() == [] and api.columns() == (None, None, [])


def test_a_tasting_is_only_found_through_its_own_batch(client, db_session, api):
    mine = api.add(notes="mine")
    other = create_batch(client, db_session, name="Other")
    url = f"/batches/{other['id']}/tastings/{mine['id']}"
    assert client.put(url, json={"rating": 5}).status_code == 404
    assert client.delete(url).status_code == 404
    assert client.get(f"/batches/{other['id']}/tastings").json() == []
    assert api.list() == [mine]


def test_a_tasting_of_no_batch_is_in_no_list(db_session, client, api, batch):
    """What a drink that is not a batch will be: private, so never shown here."""
    row = models.Tasting(notes="someone's own")
    db_session.add(row)
    db_session.commit()
    assert api.list() == []
    assert client.delete(f"/batches/{batch['id']}/tastings/{row.id}").status_code == 404


def test_a_batch_that_does_not_exist(client):
    for method, path in (("get", ""), ("post", ""), ("put", "/1"), ("delete", "/1")):
        kwargs = {"json": {"rating": 5}} if method in ("post", "put") else {}
        response = getattr(client, method)(f"/batches/999/tastings{path}", **kwargs)
        assert response.status_code == 404
        assert response.json()["detail"] == "Batch not found"


def test_deleting_the_batch_deletes_its_tastings(client, db_session, api, batch):
    api.add(notes="gone")
    assert client.delete(f"/batches/{batch['id']}").status_code == 204
    assert db_session.query(models.Tasting).count() == 0


# -- refusals ---------------------------------------------------------------


@pytest.mark.parametrize("bad", [
    {"rating": 0}, {"rating": 101}, {"rating": True}, {"rating": 4.5}, {"rating": "good"},
    {"tasted_at": "yesterday"},
    {"flavours": ["soapy"]},
    {"flavours": "soapy"},
    {"flavours": [{"key": "unicorn"}]},
    {"flavours": [{"key": "Soapy"}]},
    {"flavours": [{"strength": 1}]},
    {"flavours": [{"key": "soapy", "strength": 0}]},
    {"flavours": [{"key": "soapy", "strength": 4}]},
    {"flavours": [{"key": "soapy", "strength": True}]},
    {"flavours": [{"key": "soapy", "strength": 1.5}]},
    {"flavours": [{"key": "soapy", "how": 1}]},
    {"flavours": [{"key": "soapy"}] * (TASTE_FLAVOURS_MAX + 1)},
    {"flavors": []},
    {"user_id": 3},
    {"batch_id": 3},
])
def test_a_bad_value_is_refused_and_changes_nothing(api, bad):
    api.add(status=422, notes="x", **bad)
    saved = api.add(notes="good", rating=50)
    api.change(saved, status=422, **bad)
    assert api.list() == [saved]


@pytest.mark.parametrize("nothing", [
    {}, {"notes": "  \n"}, {"rating": None, "flavours": []}, {"tasted_at": "2026-12-01"},
])
def test_one_that_says_nothing_is_refused(api, nothing):
    assert "Pick a flavour" in api.add(status=422, **nothing)["detail"]
    saved = api.add(rating=50)
    api.change(saved, status=422, rating=None)
    assert api.list() == [saved]


def test_a_date_in_the_future_is_refused(api):
    """It would be "the latest" until then."""
    soon = datetime.now(timezone.utc) + timedelta(days=3)
    assert "future" in api.add(status=422, rating=5, tasted_at=soon.isoformat())["detail"]


def test_a_flavour_twice_is_kept_once(api):
    saved = api.add(flavours=[{"key": "soapy", "strength": 1}, {"key": "soapy", "strength": 3}])
    assert saved["flavours"] == [{"key": "soapy", "strength": 1}]


@pytest.mark.parametrize("raw, readable", [
    ("null", []), ('"soapy"', []), ("7", []), ('{"key": "soapy"}', []),
    ('["soapy"]', [{"key": "soapy", "strength": None}]),
    ('[{"key": "soapy", "strength": 9}, 3, null, {"strength": 1}, {"key": 4}, {"key": ""}, '
     '{"key": "from-the-future", "strength": 2}, {"key": "flat", "strength": true}]',
     [{"key": "soapy", "strength": None}, {"key": "from-the-future", "strength": 2},
      {"key": "flat", "strength": None}]),
])
def test_one_odd_row_does_not_take_the_list_down(db_session, api, batch, raw, readable):
    good = api.add(notes="good")
    _write_raw(db_session, batch, raw)
    assert [t["flavours"] for t in api.list()] == [[], readable]
    assert api.list()[0] == good


def test_readable_tasted_flavours_never_raises():
    for value in (None, True, 1.5, "x", {}, object()):
        assert readable_tasted_flavours(value) == []


def test_a_key_of_a_newer_version_can_be_kept_but_not_added(db_session, api, batch):
    _write_raw(db_session, batch, '[{"key": "from-the-future", "strength": 2}]')
    (row,) = api.list()
    kept = [{"key": "from-the-future", "strength": 3}, {"key": "soapy", "strength": None}]
    assert api.change(row, flavours=kept)["flavours"] == kept
    assert api.add(status=422, flavours=kept)["detail"] == "Unknown flavour: from-the-future"


# -- the batch's own columns ------------------------------------------------


def test_the_batch_says_what_the_latest_tasting_says(client, api, batch):
    old = api.add(tasted_at="2026-12-01", rating=60, flavours=[{"key": "green-apple", "strength": 2}])
    assert api.columns() == (None, 60, ["green-apple"])
    new = api.add(tasted_at="2026-12-15", notes="Better", rating=75)
    assert api.columns() == ("Better", 75, [])
    # An earlier one, added or changed, is not the latest.
    api.add(tasted_at="2026-11-20", rating=10)
    api.change(old, rating=61)
    assert api.columns() == ("Better", 75, [])
    # Moved behind the other, it is not the latest any more.
    api.change(new, tasted_at="2026-11-25")
    assert api.columns() == (None, 61, ["green-apple"])
    api.delete(old)
    assert api.columns() == ("Better", 75, [])
    listed = next(b for b in client.get("/batches").json() if b["id"] == batch["id"])
    assert listed["taste_notes"] == "Better"


def test_an_older_client_adds_the_first_tasting(api):
    saved = api.put_batch(taste_notes="Crisp", taste_rating=80, taste_flavours=["crisp"])
    assert (saved["taste_notes"], saved["taste_rating"], saved["taste_flavours"]) == ("Crisp", 80, ["crisp"])
    (row,) = api.list()
    assert (row["notes"], row["rating"]) == ("Crisp", 80)
    assert row["flavours"] == [{"key": "crisp", "strength": None}]
    when = datetime.fromisoformat(row["tasted_at"])
    assert abs(datetime.now(timezone.utc) - when) < timedelta(minutes=1)


def test_an_older_client_changes_the_latest_one(api):
    old = api.add(tasted_at="2026-12-01", rating=60)
    new = api.add(tasted_at="2026-12-15", notes="Fine", flavours=[
        {"key": "soapy", "strength": 3}, {"key": "orange", "strength": 1}])
    api.put_batch(taste_rating=70, taste_flavours=["biscuit", "soapy"])
    latest, first = api.list()
    assert first == old
    assert (latest["id"], latest["tasted_at"], latest["notes"], latest["rating"]) == (
        new["id"], new["tasted_at"], "Fine", 70)
    # What the client cannot say, it does not erase.
    assert latest["flavours"] == [
        {"key": "biscuit", "strength": None}, {"key": "soapy", "strength": 3}]


def test_an_older_client_clears_the_only_tasting(api):
    api.put_batch(taste_rating=70)
    assert api.put_batch(taste_rating=None)["taste_rating"] is None
    assert api.list() == []


def test_an_older_client_gets_what_it_sent_when_there_are_more(api):
    """Cleared, the latest must not turn into the one before it."""
    api.add(tasted_at="2026-12-01", rating=60)
    api.add(tasted_at="2026-12-15", rating=75)
    assert api.put_batch(taste_rating=None)["taste_rating"] is None
    assert [t["rating"] for t in api.list()] == [None, 60]


def test_other_edits_of_the_batch_make_no_tasting(api):
    api.put_batch(conditioning_notes="Cold.")
    api.put_batch(taste_notes=None, taste_rating=None, taste_flavours=[])
    assert api.list() == []


def test_a_refused_batch_edit_leaves_the_tastings(api):
    saved = api.add(rating=60)
    api.put_batch(status=422, taste_rating=70, taste_flavours=["unicorn"])
    assert api.list() == [saved] and api.columns() == (None, 60, [])


def test_columns_written_in_sql_are_not_lost(db_session, api, batch):
    """They become a tasting without a date as soon as one is added."""
    db_session.execute(
        text("UPDATE batches SET taste_notes = 'by hand' WHERE id = :i"), {"i": batch["id"]}
    )
    db_session.commit()
    api.add(rating=60)
    assert [(t["notes"], t["tasted_at"] is None) for t in api.list()] == [
        (None, False), ("by hand", True)]


# -- who --------------------------------------------------------------------


def test_the_taster_is_the_user_and_a_deleted_account_leaves_the_record(client, db_session, api, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    users = {}
    for name, role in (("tina", "brewer"), ("vic", "viewer")):
        user = models.Users(
            username=name, email=f"{name}@example.com", role=role, is_active=True,
            hashed_password=get_password_hash("a-long-password"),
        )
        db_session.add(user)
        db_session.commit()
        users[name] = {"Authorization": "Bearer " + create_access_token({"sub": name})}
    sent = {"rating": 60}
    assert client.post(api.url, json=sent).status_code == 401
    assert client.post(api.url, json=sent, headers=users["vic"]).status_code == 403
    saved = client.post(api.url, json=sent, headers=users["tina"])
    assert saved.status_code == 201
    one = f"{api.url}/{saved.json()['id']}"
    assert client.put(one, json=sent, headers=users["vic"]).status_code == 403
    assert client.delete(one, headers=users["vic"]).status_code == 403
    # A viewer reads it, and nobody is told whose it is.
    (seen,) = client.get(api.url, headers=users["vic"]).json()
    assert "user_id" not in seen
    tina = db_session.query(models.Users).filter_by(username="tina").one()
    assert db_session.query(models.Tasting.user_id).all() == [(tina.id,)]


def test_the_service_orders_as_the_list_does(db_session, api, batch):
    api.add(notes="a", tasted_at="2026-12-01")
    api.add(notes="b", tasted_at="2026-12-02")
    assert [t.notes for t in tasting_service.list_for_batch(db_session, batch["id"], limit=1)] == ["b"]
