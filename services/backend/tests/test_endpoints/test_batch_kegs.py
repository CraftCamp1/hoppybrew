"""The kegs of a packaging record (``batch_kegs``, ``0101``).

``POST /batches/{id}/package`` takes an optional ``kegs`` list, each keg with
its size and what went in. What these hold down:

- for a kegged batch the packaged volume is the kegs' sum, so everything that
  reads ``packaged_volume_l`` keeps working, and a different total sent
  alongside is refused rather than replaced;
- kegs left out of a request leaves the rows alone; an empty list removes
  them; bottles have none;
- a refusal leaves nothing written;
- the rows go with the batch when it is deleted, and an import makes none.

The table itself is proved on PostgreSQL in
``tests/test_migrations/test_batch_kegs_0101_postgres.py``.
"""

import Database.Models as models

from tests.test_endpoints.test_batch_packaging import FORCED, PRIMED, create_batch

THREE = [
    {"size_l": 19.0, "volume_l": 19.0},
    {"size_l": 19.0, "volume_l": 19.0},
    {"label": "The short one", "size_l": 19.0, "volume_l": 9.5},
]


def keg_record(**over):
    body = {k: v for k, v in FORCED.items() if k != "packaged_volume_l"}
    return {**body, "kegs": THREE, **over}


def package(client, batch_id, body):
    return client.post(f"/batches/{batch_id}/package", json=body)


def rows(db_session, batch_id):
    db_session.expire_all()
    return (
        db_session.query(models.BatchKeg)
        .filter(models.BatchKeg.batch_id == batch_id)
        .order_by(models.BatchKeg.position)
        .all()
    )


# ---------------------------------------------------------------------------
# writing the list
# ---------------------------------------------------------------------------


def test_the_kegs_are_stored_in_order_and_the_total_is_their_sum(client, db_session):
    batch = create_batch(client, db_session)
    response = package(client, batch["id"], keg_record())
    assert response.status_code == 200, response.text
    saved = response.json()["batch"]
    assert saved["status"] == "conditioning"
    assert saved["packaged_volume_l"] == 47.5
    assert [
        (k["position"], k["label"], k["size_l"], k["volume_l"]) for k in saved["kegs"]
    ] == [
        (1, None, 19.0, 19.0),
        (2, None, 19.0, 19.0),
        (3, "The short one", 19.0, 9.5),
    ]
    # And on a plain read of the batch.
    read = client.get(f"/batches/{batch['id']}").json()
    assert [k["volume_l"] for k in read["kegs"]] == [19.0, 19.0, 9.5]
    assert read["packaged_volume_l"] == 47.5


def test_a_record_without_kegs_is_what_it_always_was(client, db_session):
    batch = create_batch(client, db_session)
    response = package(client, batch["id"], FORCED)
    assert response.status_code == 200, response.text
    saved = response.json()["batch"]
    assert saved["kegs"] == []
    assert saved["packaged_volume_l"] == 19.0
    assert rows(db_session, batch["id"]) == []


def test_the_same_total_sent_alongside_is_accepted(client, db_session):
    batch = create_batch(client, db_session)
    response = package(client, batch["id"], keg_record(packaged_volume_l=47.5))
    assert response.status_code == 200, response.text
    assert response.json()["batch"]["packaged_volume_l"] == 47.5


def test_a_different_total_sent_alongside_is_refused_and_nothing_is_written(
    client, db_session
):
    batch = create_batch(client, db_session)
    response = package(client, batch["id"], keg_record(packaged_volume_l=40.0))
    assert response.status_code == 422, response.text
    assert "47.5 L" in response.json()["detail"]
    assert "40 L" in response.json()["detail"]
    row = db_session.query(models.Batches).filter_by(id=batch["id"]).one()
    assert row.status == "fermenting"
    assert row.packaging_date is None
    assert rows(db_session, batch["id"]) == []


def test_a_keg_cannot_hold_more_than_its_size_or_nothing(client, db_session):
    batch = create_batch(client, db_session)
    for keg in (
        {"size_l": 19.0, "volume_l": 19.5},
        {"size_l": 19.0, "volume_l": 0},
        {"size_l": 0, "volume_l": 1.0},
        {"size_l": 19.0},
        {"size_l": 19.0, "volume_l": 9.5, "colour": "red"},
    ):
        response = package(client, batch["id"], keg_record(kegs=[keg]))
        assert response.status_code == 422, (keg, response.text)
    assert rows(db_session, batch["id"]) == []


def test_a_blank_label_is_stored_as_none(client, db_session):
    batch = create_batch(client, db_session)
    kegs = [{"label": "   ", "size_l": 19.0, "volume_l": 10.0}]
    response = package(client, batch["id"], keg_record(kegs=kegs))
    assert response.status_code == 200, response.text
    assert response.json()["batch"]["kegs"][0]["label"] is None


# ---------------------------------------------------------------------------
# editing the record
# ---------------------------------------------------------------------------


def test_kegs_left_out_of_a_later_save_stay(client, db_session):
    batch = create_batch(client, db_session)
    assert package(client, batch["id"], keg_record()).status_code == 200
    # An edit from a client that knows nothing of kegs: same total, new date.
    later = {**FORCED, "packaged_volume_l": 47.5, "packaging_date": "2026-10-22"}
    response = package(client, batch["id"], later)
    assert response.status_code == 200, response.text
    saved = response.json()["batch"]
    assert saved["packaging_date"] == "2026-10-22"
    assert [k["volume_l"] for k in saved["kegs"]] == [19.0, 19.0, 9.5]
    assert saved["packaged_volume_l"] == 47.5
    # Without a total at all it is still their sum, not null.
    response = package(client, batch["id"], keg_record(kegs=None))
    assert response.status_code == 200, response.text
    assert response.json()["batch"]["packaged_volume_l"] == 47.5


def test_a_total_that_contradicts_the_kegs_it_keeps_is_refused(client, db_session):
    batch = create_batch(client, db_session)
    assert package(client, batch["id"], keg_record()).status_code == 200
    response = package(client, batch["id"], {**FORCED, "packaged_volume_l": 19.0})
    assert response.status_code == 422, response.text
    assert "the kegs this batch lists" in response.json()["detail"]
    row = db_session.query(models.Batches).filter_by(id=batch["id"]).one()
    assert row.packaged_volume_l == 47.5


def test_a_new_list_replaces_the_old_one(client, db_session):
    batch = create_batch(client, db_session)
    assert package(client, batch["id"], keg_record()).status_code == 200
    before = {k.id for k in rows(db_session, batch["id"])}
    two = [{"size_l": 19.0, "volume_l": 18.0}, {"size_l": 9.5, "volume_l": 9.5}]
    response = package(client, batch["id"], keg_record(kegs=two))
    assert response.status_code == 200, response.text
    saved = response.json()["batch"]
    assert [(k["position"], k["size_l"], k["volume_l"]) for k in saved["kegs"]] == [
        (1, 19.0, 18.0),
        (2, 9.5, 9.5),
    ]
    assert saved["packaged_volume_l"] == 27.5
    after = rows(db_session, batch["id"])
    assert len(after) == 2
    assert before.isdisjoint({k.id for k in after})


def test_an_empty_list_removes_the_kegs_and_the_total_is_typed_again(
    client, db_session
):
    batch = create_batch(client, db_session)
    assert package(client, batch["id"], keg_record()).status_code == 200
    response = package(client, batch["id"], {**FORCED, "kegs": []})
    assert response.status_code == 200, response.text
    saved = response.json()["batch"]
    assert saved["kegs"] == []
    assert saved["packaged_volume_l"] == 19.0
    assert rows(db_session, batch["id"]) == []


# ---------------------------------------------------------------------------
# bottles, and both
# ---------------------------------------------------------------------------


def test_bottles_have_no_kegs(client, db_session):
    batch = create_batch(client, db_session)
    response = package(client, batch["id"], {**PRIMED, "kegs": THREE})
    assert response.status_code == 422, response.text
    assert "bottled" in response.json()["detail"]
    # An empty list, or none, is what a bottled record always sent.
    response = package(client, batch["id"], {**PRIMED, "kegs": []})
    assert response.status_code == 200, response.text
    assert response.json()["batch"]["kegs"] == []
    assert response.json()["batch"]["packaged_volume_l"] == 19.0


def test_changing_a_record_to_bottles_removes_its_kegs(client, db_session):
    batch = create_batch(client, db_session)
    assert package(client, batch["id"], keg_record()).status_code == 200
    response = package(client, batch["id"], PRIMED)
    assert response.status_code == 200, response.text
    saved = response.json()["batch"]
    assert saved["package_type"] == "bottles"
    assert saved["kegs"] == []
    assert saved["packaged_volume_l"] == 19.0
    assert rows(db_session, batch["id"]) == []


def test_with_bottles_as_well_the_total_is_typed_and_at_least_the_kegs(
    client, db_session
):
    batch = create_batch(client, db_session)
    one = [{"size_l": 19.0, "volume_l": 19.0}]
    both = keg_record(package_type="both", kegs=one)
    response = package(client, batch["id"], {**both, "packaged_volume_l": 15.0})
    assert response.status_code == 422, response.text
    assert "less than" in response.json()["detail"]
    response = package(client, batch["id"], {**both, "packaged_volume_l": 23.0})
    assert response.status_code == 200, response.text
    saved = response.json()["batch"]
    # The rest went into bottles: the total is not the kegs' sum.
    assert saved["packaged_volume_l"] == 23.0
    assert [k["volume_l"] for k in saved["kegs"]] == [19.0]
    # No total typed is a gap, not a refusal, as everywhere on this record.
    response = package(client, batch["id"], both)
    assert response.status_code == 200, response.text
    assert response.json()["batch"]["packaged_volume_l"] is None


# ---------------------------------------------------------------------------
# the rest of the batch's life
# ---------------------------------------------------------------------------


def test_deleting_the_batch_deletes_its_kegs_and_only_its(client, db_session):
    first = create_batch(client, db_session, name="Kegs One")
    second = create_batch(client, db_session, name="Kegs Two")
    assert package(client, first["id"], keg_record()).status_code == 200
    assert package(client, second["id"], keg_record(kegs=THREE[:1])).status_code == 200
    response = client.delete(f"/batches/{first['id']}")
    assert response.status_code == 204, response.text
    assert rows(db_session, first["id"]) == []
    assert len(rows(db_session, second["id"])) == 1


def test_the_losses_read_the_kegs_sum_as_the_packaged_volume(client, db_session):
    batch = create_batch(client, db_session)
    assert package(client, batch["id"], keg_record()).status_code == 200
    row = db_session.query(models.Batches).filter_by(id=batch["id"]).one()
    # One number, as before: nothing downstream needs to know about kegs.
    assert row.packaged_volume_l == sum(k.volume_l for k in row.kegs) == 47.5


def test_the_request_documents_its_kegs():
    from Database import Schemas as schemas

    request = schemas.BatchPackageRequest.model_json_schema()
    assert "kegs" in request["properties"]
    assert set(request["$defs"]["BatchKegInput"]["required"]) == {"size_l", "volume_l"}
    assert "kegs" in schemas.Batch.model_json_schema()["properties"]
