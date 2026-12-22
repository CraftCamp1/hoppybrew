"""The flavours of a batch's tasting (``batches.taste_flavours``).

- a plain field of ``PUT /batches/{id}``, like the notes and the rating;
- **strict on write**: a key nobody knows, a word instead of a key, or
  anything that is not a list is a 422 and the stored list stays;
- **tolerant on read**: whatever the column holds, the batch and the batch
  list are readable, and an unknown key comes back as it is;
- a key of a newer HoppyBrew that is on the batch already can be sent back.

``test_the_keys_are_the_contract`` holds ``Database.flavours`` to the file
that ``test/lib/flavours.spec.ts`` holds the wheel's content to.
"""

import json
import re
from pathlib import Path

import pytest
from sqlalchemy import text

import Database.Models as models
from Database.flavours import FLAVOUR_KEYS, TASTE_FLAVOURS_MAX, readable_flavours

from tests.test_endpoints.test_batch_taste import create_batch

CONTRACT = Path(__file__).resolve().parents[1] / "fixtures" / "flavour_keys_contract.json"


def test_the_keys_are_the_contract():
    assert list(FLAVOUR_KEYS) == json.loads(CONTRACT.read_text())["keys"]


def test_every_key_can_be_written():
    """One that the schema's own pattern refuses could never be picked."""
    assert len(set(FLAVOUR_KEYS)) == len(FLAVOUR_KEYS)
    for key in FLAVOUR_KEYS:
        assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", key) and len(key) <= 48


def _put(client, batch, flavours):
    return client.put(f"/batches/{batch['id']}", json={"taste_flavours": flavours})


def _stored(client, batch):
    return client.get(f"/batches/{batch['id']}").json()["taste_flavours"]


def _write_raw(db_session, batch, value):
    db_session.execute(
        text("UPDATE batches SET taste_flavours = :v WHERE id = :i"),
        {"v": value, "i": batch["id"]},
    )
    db_session.commit()
    db_session.expire_all()


def test_a_new_batch_has_no_flavours(client, db_session):
    batch = create_batch(client, db_session)
    assert batch["taste_flavours"] == []
    assert _stored(client, batch) == []


@pytest.mark.parametrize("status", ["conditioning", "complete", "archived"])
def test_flavours_are_saved_in_the_order_they_were_picked(client, db_session, status):
    """Also while it conditions: a beer is tasted before it is finished."""
    batch = create_batch(client, db_session, status=status)
    response = _put(client, batch, ["soapy", "biscuit", "soapy"])
    assert response.status_code == 200, response.text
    assert response.json()["taste_flavours"] == ["soapy", "biscuit"]
    assert _stored(client, batch) == ["soapy", "biscuit"]
    listed = client.get("/batches").json()
    assert next(b for b in listed if b["id"] == batch["id"])["taste_flavours"] == [
        "soapy", "biscuit",
    ]


@pytest.mark.parametrize("empty", [None, []])
def test_clearing_them_stores_null(client, db_session, empty):
    batch = create_batch(client, db_session)
    _put(client, batch, ["soapy"])
    assert _put(client, batch, empty).status_code == 200
    assert _stored(client, batch) == []
    assert db_session.query(models.Batches.id).filter(
        models.Batches.taste_flavours.is_(None)
    ).all() == [(batch["id"],)]


def test_other_edits_leave_them_alone(client, db_session):
    batch = create_batch(client, db_session)
    _put(client, batch, ["soapy"])
    client.put(f"/batches/{batch['id']}", json={"taste_rating": 40})
    assert _stored(client, batch) == ["soapy"]


@pytest.mark.parametrize(
    "bad",
    [
        ["no-such-flavour"],
        ["soapy", "no-such-flavour"],
        ["Soapy"],
        ["soapy "],
        [""],
        [1],
        [None],
        [["soapy"]],
        "soapy",
        {"soapy": True},
        ["soapy"] * (TASTE_FLAVOURS_MAX + 1),
    ],
)
def test_anything_else_is_refused_and_changes_nothing(client, db_session, bad):
    batch = create_batch(client, db_session)
    _put(client, batch, ["biscuit"])
    assert _put(client, batch, bad).status_code == 422
    assert _stored(client, batch) == ["biscuit"]


def test_the_refusal_names_the_flavour(client, db_session):
    batch = create_batch(client, db_session)
    assert _put(client, batch, ["soapy", "unicorn"]).json()["detail"] == (
        "Unknown flavour: unicorn"
    )


def test_an_unknown_key_that_is_stored_is_readable_and_can_be_kept(client, db_session):
    """Written by a newer HoppyBrew, then the server went back a version."""
    batch = create_batch(client, db_session)
    _write_raw(db_session, batch, '["from-the-future", "soapy"]')
    assert _stored(client, batch) == ["from-the-future", "soapy"]
    assert client.get("/batches").status_code == 200

    response = _put(client, batch, ["from-the-future", "biscuit"])
    assert response.status_code == 200, response.text
    assert _stored(client, batch) == ["from-the-future", "biscuit"]
    # Once taken off, it is unknown like any other.
    _put(client, batch, ["biscuit"])
    assert _put(client, batch, ["from-the-future"]).status_code == 422


@pytest.mark.parametrize(
    "raw, readable",
    [
        ("null", []),
        ('"soapy"', []),
        ('{"soapy": 1}', []),
        ("7", []),
        ('["soapy", 3, null, "", ["x"], "soapy"]', ["soapy"]),
    ],
)
def test_whatever_is_stored_the_batch_is_readable(client, db_session, raw, readable):
    batch = create_batch(client, db_session)
    _write_raw(db_session, batch, raw)
    assert _stored(client, batch) == readable
    assert client.get("/batches").status_code == 200


def test_readable_flavours_never_raises():
    for value in (None, True, 1.5, "x", {}, object()):
        assert readable_flavours(value) == []


def test_a_new_batch_of_the_same_recipe_starts_without_them(client, db_session):
    """A tasting belongs to one batch: nothing copies it to the next."""
    batch = create_batch(client, db_session, status="complete")
    _put(client, batch, ["soapy"])
    recipe = db_session.query(models.Recipes).filter_by(name="Taste Recipe").first()
    again = client.post("/batches", json={
        "recipe_id": recipe.origin_recipe_id or recipe.id, "batch_name": "Again",
        "batch_number": 2, "batch_size": 20.0, "brewer": "T",
        "brew_date": "2026-10-01T12:00:00",
    })
    assert again.status_code == 201, again.text
    assert again.json()["taste_flavours"] == []


def test_a_batch_cannot_be_created_with_flavours(client, db_session):
    batch = create_batch(client, db_session)
    response = client.post("/batches", json={
        "recipe_id": batch["recipe_id"], "batch_name": "X", "batch_number": 3,
        "batch_size": 20.0, "brewer": "T", "brew_date": "2026-10-01T12:00:00",
        "taste_flavours": ["soapy"],
    })
    assert response.status_code == 422
