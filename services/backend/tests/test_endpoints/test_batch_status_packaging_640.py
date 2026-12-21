"""``PUT /batches/{id}/status`` and the packaging record (#640, 2.3.0).

The status route used to move a batch into ``complete`` with no packaging
record at all: no packaging date, no package type. The calendar, the
ready-to-drink date and the ABV then have nothing to go on.

A finished beer has a packaging record, so ``complete`` is refused on this
route while the batch has none. Since 2.3.0 packaging is the step from
fermenting into conditioning: ``POST /batches/{id}/package`` (the Package
form) writes the record and makes that move, or, on a batch already in
conditioning, writes the record only. What still works:

- every other move (the planning card, brew day, fermenting, the plain move
  into conditioning, archive);
- ``conditioning -> complete`` for a batch that has a record;
- every move back, and archiving, for a batch that has no record. A batch
  marked complete without one (an imported one) gets a record by going back
  to conditioning and through the Package form;
- the legacy ``packaging`` status has no way in, only out;
- the Brewfather import, which writes the batch with its status directly.
"""

from datetime import datetime

import pytest

import Database.Models as models

FORCED = {
    "packaging_date": "2026-10-21",
    "package_type": "keg",
    "carbonation_method": "forced",
    "carb_pressure_psi": 10.8,
    "carb_temp_c": 4.0,
}


def _batch(client, db_session, status, name="Status 640 Recipe"):
    response = client.post(
        "/recipes",
        json={
            "name": name,
            "version": 1,
            "type": "Ale",
            "brewer": "Tester",
            "batch_size": 20.0,
            "boil_size": 25.0,
            "boil_time": 60,
            "hops": [{"name": "Cascade"}],
            "fermentables": [{"name": "Pale Malt"}],
            "yeasts": [{"name": "Ale Yeast"}],
        },
    )
    assert response.status_code == 201, response.text
    recipe = db_session.query(models.Recipes).filter(models.Recipes.name == name).one()
    response = client.post(
        "/batches",
        json={
            "recipe_id": recipe.id,
            "batch_name": "Status 640",
            "batch_number": 1,
            "batch_size": 20.0,
            "brewer": "Test Brewer",
            "brew_date": datetime(2026, 9, 1, 12, 0, 0).isoformat(),
            "status": status,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _put_status(client, batch_id, status):
    return client.put(f"/batches/{batch_id}/status", json={"status": status})


def _history(client, batch_id):
    return client.get(f"/batches/{batch_id}/workflow").json()


# ---------------------------------------------------------------------------
# refused without a record
# ---------------------------------------------------------------------------


def test_conditioning_without_a_record_cannot_be_marked_complete(client, db_session):
    batch = _batch(client, db_session, "conditioning")
    before = len(_history(client, batch["id"]))

    response = _put_status(client, batch["id"], "complete")

    assert response.status_code == 400, response.text
    detail = response.json()["detail"]
    assert "no packaging record" in detail
    assert "Package form" in detail
    db_session.expire_all()
    assert db_session.get(models.Batches, batch["id"]).status == "conditioning"
    assert len(_history(client, batch["id"])) == before


def test_packaging_without_a_record_cannot_be_marked_complete(client, db_session):
    # A batch can be created at any status (the duplicate action), so one can
    # sit in the legacy packaging status with no record.
    batch = _batch(client, db_session, "packaging")

    response = _put_status(client, batch["id"], "complete")

    assert response.status_code == 400, response.text
    assert "no packaging record" in response.json()["detail"]
    db_session.expire_all()
    assert db_session.get(models.Batches, batch["id"]).status == "packaging"


@pytest.mark.parametrize("source", ["fermenting", "conditioning", "complete"])
def test_nothing_moves_into_packaging(client, db_session, source):
    batch = _batch(client, db_session, source, name=f"Into packaging {source}")
    client.post(f"/batches/{batch['id']}/package", json=FORCED)

    response = _put_status(client, batch["id"], "packaging")

    assert response.status_code == 400, response.text


# ---------------------------------------------------------------------------
# still allowed
# ---------------------------------------------------------------------------


def test_the_whole_workflow_through_the_package_form(client, db_session):
    batch = _batch(client, db_session, "planning")
    for status in ("brewing", "fermenting"):
        assert _put_status(client, batch["id"], status).status_code == 200, status

    packaged = client.post(f"/batches/{batch['id']}/package", json=FORCED)
    assert packaged.status_code == 200, packaged.text
    assert packaged.json()["batch"]["status"] == "conditioning"

    response = _put_status(client, batch["id"], "complete")
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "complete"

    assert _put_status(client, batch["id"], "archived").status_code == 200


def test_the_plain_move_and_a_record_later_reach_complete(client, db_session):
    batch = _batch(client, db_session, "fermenting")
    assert _put_status(client, batch["id"], "conditioning").status_code == 200

    packaged = client.post(f"/batches/{batch['id']}/package", json=FORCED)
    assert packaged.status_code == 200, packaged.text
    assert packaged.json()["batch"]["status"] == "conditioning"
    assert _put_status(client, batch["id"], "complete").status_code == 200


def test_a_recorded_batch_moves_back_and_forth(client, db_session):
    batch = _batch(client, db_session, "conditioning")
    assert client.post(f"/batches/{batch['id']}/package", json=FORCED).status_code == 200

    for status in ("complete", "conditioning", "fermenting", "conditioning", "complete"):
        response = _put_status(client, batch["id"], status)
        assert response.status_code == 200, (status, response.text)


@pytest.mark.parametrize(
    "status", ["planning", "brewing", "fermenting", "conditioning", "packaging", "complete"]
)
def test_a_batch_without_a_record_can_still_be_archived(client, db_session, status):
    batch = _batch(client, db_session, status, name=f"Archive {status}")

    response = _put_status(client, batch["id"], "archived")

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "archived"


def test_a_batch_without_a_record_can_still_go_back(client, db_session):
    batch = _batch(client, db_session, "packaging")

    response = _put_status(client, batch["id"], "conditioning")

    assert response.status_code == 200, response.text
    # And from there the Package form writes the record and moves it on.
    packaged = client.post(f"/batches/{batch['id']}/package", json=FORCED)
    assert packaged.status_code == 200, packaged.text
    assert _put_status(client, batch["id"], "complete").status_code == 200


def test_complete_without_a_record_goes_back_through_the_package_form(
    client, db_session
):
    """An imported batch is complete with no record: the way to give it one."""
    batch = _batch(client, db_session, "complete")

    response = _put_status(client, batch["id"], "conditioning")
    assert response.status_code == 200, response.text
    packaged = client.post(f"/batches/{batch['id']}/package", json=FORCED)
    assert packaged.status_code == 200, packaged.text
    assert _put_status(client, batch["id"], "complete").status_code == 200
