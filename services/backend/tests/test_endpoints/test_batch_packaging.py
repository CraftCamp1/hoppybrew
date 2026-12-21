"""POST /batches/{id}/package, and the #399 status write path.

Design note sections 4.1 and 4.3. What these hold down:

- packaging is the step from fermenting into conditioning (2.3.0): from
  fermenting the record moves the batch, from conditioning it is written
  without a status change;
- the source status is validated **before** anything is written, so a request
  from any other status leaves no field and no history row behind;
- ``packaging_date`` and ``package_type`` are the only hard requirements;
- every unit is bounded at the schema, so the carbonation functions never see
  a value they would refuse;
- the resulting CO2 volumes are derived on read and never stored;
- ``PUT /batches/{id}`` refuses ``status`` with a 422, and
  ``PUT /batches/{id}/status`` stays the one status path.

The migrations that add these columns are proved separately against a real
PostgreSQL in ``tests/test_migrations/test_t7b1_packaging_postgres.py``; here
the schema comes from ``create_all``, as everywhere else in the SQLite suite.
"""

from datetime import date, datetime

import Database.Models as models


def create_batch(client, db_session, status="fermenting", name="Packaging Recipe"):
    """A batch in ``status``, created through the API like its neighbours do."""
    recipe_payload = {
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
        "miscs": [{"name": "Irish Moss"}],
    }
    response = client.post("/recipes", json=recipe_payload)
    assert response.status_code == 201, response.text
    recipe = db_session.query(models.Recipes).filter(models.Recipes.name == name).one()

    response = client.post(
        "/batches",
        json={
            "recipe_id": recipe.id,
            "batch_name": "Packaging Batch",
            "batch_number": 1,
            "batch_size": 20.0,
            "brewer": "Test Brewer",
            "brew_date": datetime(2026, 9, 1, 12, 0, 0).isoformat(),
            "status": status,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


FORCED = {
    "packaging_date": "2026-10-21",
    "package_type": "keg",
    "packaged_volume_l": 19.0,
    "carbonation_method": "forced",
    "target_co2_volumes": 2.4,
    "carb_pressure_psi": 10.8,
    "carb_temp_c": 4.0,
}

PRIMED = {
    "packaging_date": "2026-10-21",
    "package_type": "bottles",
    "packaged_volume_l": 19.0,
    "carbonation_method": "priming",
    "priming_sugar_type": "table",
    "priming_sugar_g": 111.0,
    "priming_temp_c": 20.0,
}


# ---------------------------------------------------------------------------
# the happy paths
# ---------------------------------------------------------------------------


def test_packaging_writes_the_record_and_makes_the_transition(client, db_session):
    batch = create_batch(client, db_session)

    response = client.post(f"/batches/{batch['id']}/package", json=FORCED)
    assert response.status_code == 200, response.text
    body = response.json()

    saved = body["batch"]
    assert saved["status"] == "conditioning"
    # Conditioning starts on the packaging date.
    assert saved["conditioning_start_date"] == "2026-10-21"
    assert saved["packaging_date"] == "2026-10-21"
    assert saved["package_type"] == "keg"
    assert saved["packaged_volume_l"] == 19.0
    assert saved["carbonation_method"] == "forced"
    assert saved["carb_pressure_psi"] == 10.8
    assert saved["carb_temp_c"] == 4.0

    row = (
        db_session.query(models.Batches)
        .filter(models.Batches.id == batch["id"])
        .one()
    )
    assert row.status == "conditioning"
    assert row.packaging_date == date(2026, 10, 21)


def test_packaging_records_one_workflow_history_row(client, db_session):
    batch = create_batch(client, db_session)

    client.post(f"/batches/{batch['id']}/package", json=FORCED)

    history = client.get(f"/batches/{batch['id']}/workflow").json()
    transitions = [
        (entry["from_status"], entry["to_status"]) for entry in history
    ]
    assert transitions.count(("fermenting", "conditioning")) == 1
    assert all(to != "packaging" for _, to in transitions)


def test_the_history_row_carries_the_note(client, db_session):
    batch = create_batch(client, db_session)

    client.post(
        f"/batches/{batch['id']}/package",
        json={**FORCED, "notes": "Kegged at 10.8 psi."},
    )

    history = client.get(f"/batches/{batch['id']}/workflow").json()
    packaging = next(e for e in history if e["to_status"] == "conditioning")
    assert packaging["notes"] == "Kegged at 10.8 psi."


def test_only_the_two_hard_fields_are_required(client, db_session):
    """Everything else is genuinely unknown on most batches (4.3)."""
    batch = create_batch(client, db_session)

    response = client.post(
        f"/batches/{batch['id']}/package",
        json={"packaging_date": "2026-10-21", "package_type": "bottles"},
    )
    assert response.status_code == 200, response.text
    saved = response.json()["batch"]
    assert saved["status"] == "conditioning"
    # Nothing invented to fill the gaps: a missing value is null, never 0.
    assert saved["packaged_volume_l"] is None
    assert saved["carbonation_method"] is None
    assert saved["co2_volumes"] is None
    assert saved["ready_to_drink_date"] is None


# ---------------------------------------------------------------------------
# the derived CO2 volumes
# ---------------------------------------------------------------------------


def test_forced_carbonation_returns_the_volumes_it_implies(client, db_session):
    """10.8 psi at 4 C is 2.40 volumes -- the calculation that identified the
    unit of ``brewfather_data.carbonation.force`` as psi (design note 1.3)."""
    batch = create_batch(client, db_session)

    body = client.post(f"/batches/{batch['id']}/package", json=FORCED).json()

    assert abs(body["co2_volumes"] - 2.40) < 0.01
    assert abs(body["batch"]["co2_volumes"] - 2.40) < 0.01


def test_priming_returns_the_volumes_it_implies(client, db_session):
    """The release-7 reference case read backwards: 111 g of table sugar in
    19 L of beer last at 20 C is the 2.4-volume answer, so the inverse of it
    comes back at 2.4."""
    batch = create_batch(client, db_session)

    body = client.post(f"/batches/{batch['id']}/package", json=PRIMED).json()

    assert abs(body["co2_volumes"] - 2.40) < 0.01


def test_the_volumes_are_not_stored(client, db_session):
    """3.2: deliberately derived, so it cannot drift from its own inputs."""
    batch = create_batch(client, db_session)
    client.post(f"/batches/{batch['id']}/package", json=FORCED)

    assert not hasattr(models.Batches, "co2_volumes_column")
    columns = {column.name for column in models.Batches.__table__.columns}
    assert "co2_volumes" not in columns

    # Change an input in the database and the derived number follows it, which
    # a stored copy would not.
    row = (
        db_session.query(models.Batches)
        .filter(models.Batches.id == batch["id"])
        .one()
    )
    row.carb_pressure_psi = 26.1
    db_session.commit()

    refetched = client.get(f"/batches/{batch['id']}").json()
    assert abs(refetched["co2_volumes"] - 3.84) < 0.02


def test_an_incomplete_carbonation_record_derives_nothing(client, db_session):
    """A method with no numbers behind it reads "not recorded", not 0.

    This is the shape of all 33 backfilled live rows: the method is known and
    the pressure or the sugar is not.
    """
    batch = create_batch(client, db_session)

    body = client.post(
        f"/batches/{batch['id']}/package",
        json={
            "packaging_date": "2026-10-21",
            "package_type": "keg",
            "carbonation_method": "forced",
        },
    ).json()

    assert body["co2_volumes"] is None
    assert body["batch"]["co2_volumes"] is None


def test_carbonation_method_none_derives_nothing(client, db_session):
    batch = create_batch(client, db_session)

    body = client.post(
        f"/batches/{batch['id']}/package",
        json={
            "packaging_date": "2026-10-21",
            "package_type": "bottles",
            "carbonation_method": "none",
        },
    ).json()

    assert body["batch"]["carbonation_method"] == "none"
    assert body["co2_volumes"] is None


# ---------------------------------------------------------------------------
# ABV
# ---------------------------------------------------------------------------


def test_abv_is_computed_from_og_and_fg(client, db_session):
    batch = create_batch(client, db_session)

    body = client.post(
        f"/batches/{batch['id']}/package",
        json={**FORCED, "measured_og": 1.054, "measured_fg": 1.012},
    ).json()

    # (1.054 - 1.012) * 131.25 = 5.5125
    assert abs(body["batch"]["measured_abv"] - 5.5125) < 1e-6


def test_an_explicit_abv_overrides_the_computed_one(client, db_session):
    """A refractometer or a lab figure legitimately differs from the formula."""
    batch = create_batch(client, db_session)

    body = client.post(
        f"/batches/{batch['id']}/package",
        json={
            **FORCED,
            "measured_og": 1.054,
            "measured_fg": 1.012,
            "measured_abv": 5.8,
        },
    ).json()

    assert body["batch"]["measured_abv"] == 5.8


def test_abv_stays_empty_when_only_one_gravity_is_given(client, db_session):
    batch = create_batch(client, db_session)

    body = client.post(
        f"/batches/{batch['id']}/package",
        json={**FORCED, "measured_og": 1.054},
    ).json()

    assert body["batch"]["measured_abv"] is None


def test_gravities_the_wrong_way_round_are_saved_without_an_abv(client, db_session):
    """The gravities are what he measured; the record is not refused for them."""
    batch = create_batch(client, db_session)

    response = client.post(
        f"/batches/{batch['id']}/package",
        json={**FORCED, "measured_og": 1.010, "measured_fg": 1.020},
    )
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["batch"]["measured_og"] == 1.010
    assert body["batch"]["measured_fg"] == 1.020
    assert body["batch"]["measured_abv"] is None
    assert any("not above" in warning for warning in body["warnings"])


# ---------------------------------------------------------------------------
# soft warnings -- never errors (4.3)
# ---------------------------------------------------------------------------


def test_a_missing_fg_warns_and_still_saves(client, db_session):
    batch = create_batch(client, db_session)

    response = client.post(f"/batches/{batch['id']}/package", json=FORCED)
    assert response.status_code == 200
    body = response.json()

    assert body["batch"]["status"] == "conditioning"
    assert any("FG" in warning for warning in body["warnings"])


def test_packaging_before_the_brew_date_warns_and_still_saves(client, db_session):
    """Live has one such row (batch 24, bottled 18 days before it was brewed).

    The migration keeps it because it is the brewer's record; the endpoint warns
    so it cannot be entered again by accident. Neither refuses it.
    """
    batch = create_batch(client, db_session)

    response = client.post(
        f"/batches/{batch['id']}/package",
        json={**FORCED, "packaging_date": "2026-08-01"},
    )
    assert response.status_code == 200
    body = response.json()

    assert body["batch"]["packaging_date"] == "2026-08-01"
    assert any("before the brew date" in warning for warning in body["warnings"])


def test_priming_with_no_sugar_amount_warns(client, db_session):
    """The shape of the 7 live ``Sugar`` rows: method known, amount not."""
    batch = create_batch(client, db_session)

    body = client.post(
        f"/batches/{batch['id']}/package",
        json={
            "packaging_date": "2026-10-21",
            "package_type": "bottles",
            "carbonation_method": "priming",
        },
    ).json()

    assert any("priming sugar amount" in w for w in body["warnings"])


def test_a_complete_forced_record_warns_about_nothing_but_the_fg(client, db_session):
    batch = create_batch(client, db_session)

    body = client.post(
        f"/batches/{batch['id']}/package",
        json={**FORCED, "measured_og": 1.054, "measured_fg": 1.012},
    ).json()

    assert body["warnings"] == []


# ---------------------------------------------------------------------------
# refusals
# ---------------------------------------------------------------------------


def test_a_missing_packaging_date_is_a_422(client, db_session):
    batch = create_batch(client, db_session)

    response = client.post(
        f"/batches/{batch['id']}/package", json={"package_type": "keg"}
    )
    assert response.status_code == 422, response.text


def test_a_missing_package_type_is_a_422(client, db_session):
    batch = create_batch(client, db_session)

    response = client.post(
        f"/batches/{batch['id']}/package", json={"packaging_date": "2026-10-21"}
    )
    assert response.status_code == 422, response.text


def test_an_unknown_package_type_is_a_422_naming_the_options(client, db_session):
    """A Literal rather than a CHECK violation: the brewer gets the four words."""
    batch = create_batch(client, db_session)

    response = client.post(
        f"/batches/{batch['id']}/package",
        json={"packaging_date": "2026-10-21", "package_type": "firkin"},
    )
    assert response.status_code == 422, response.text
    assert "keg" in response.text


def test_the_wrong_source_status_is_a_400_that_writes_nothing(client, db_session):
    """Order of operations, asserted: validate, then mutate.

    A batch still on brew day has not been fermented, let alone packaged.
    """
    batch = create_batch(client, db_session, status="brewing")

    response = client.post(f"/batches/{batch['id']}/package", json=FORCED)
    assert response.status_code == 400, response.text
    assert "brewing" in response.json()["detail"]

    row = (
        db_session.query(models.Batches)
        .filter(models.Batches.id == batch["id"])
        .one()
    )
    assert row.status == "brewing"
    assert row.packaging_date is None
    assert row.package_type is None
    assert row.carbonation_method is None

    history = client.get(f"/batches/{batch['id']}/workflow").json()
    assert all(entry["to_status"] == "brewing" for entry in history)
    assert (
        db_session.query(models.BatchTask)
        .filter(models.BatchTask.batch_id == batch["id"])
        .count()
        == 0
    )


def test_a_complete_batch_is_refused_and_keeps_its_record(client, db_session):
    """The one the state machine does **not** catch, found in review.

    ``BATCH_STATUS_TRANSITIONS`` allowed ``complete -> packaging`` ("can go
    back if needed"), so ``validate_status_transition`` passed a complete batch
    straight through. The write then assigns all 14 fields from the request,
    which means a complete batch sent here with only the two required fields
    gets a 200, moves backwards, and loses the OG, ABV and carbonation method
    that the ``0065`` backfill gave it. Live has 2 complete batches today, and
    T7d turns every batch into one.
    """
    batch = create_batch(client, db_session, status="conditioning")
    assert (
        client.post(
            f"/batches/{batch['id']}/package",
            json={**FORCED, "measured_og": 1.074, "measured_abv": 8.5},
        ).status_code
        == 200
    )
    assert (
        client.put(
            f"/batches/{batch['id']}/status", json={"status": "complete"}
        ).status_code
        == 200
    )

    before = (
        db_session.query(models.Batches)
        .filter(models.Batches.id == batch["id"])
        .one()
    )
    kept = {
        "packaging_date": before.packaging_date,
        "package_type": before.package_type,
        "measured_og": before.measured_og,
        "measured_abv": before.measured_abv,
        "carbonation_method": before.carbonation_method,
        "carb_pressure_psi": before.carb_pressure_psi,
    }
    assert all(value is not None for value in kept.values())
    history_before = len(client.get(f"/batches/{batch['id']}/workflow").json())

    # The two required fields and nothing else -- the request that used to
    # NULL everything above.
    response = client.post(
        f"/batches/{batch['id']}/package",
        json={"packaging_date": "2026-11-01", "package_type": "bottles"},
    )
    assert response.status_code == 400, response.text
    detail = response.json()["detail"]
    assert "complete" in detail
    assert "conditioning" in detail

    db_session.expire_all()
    after = (
        db_session.query(models.Batches)
        .filter(models.Batches.id == batch["id"])
        .one()
    )
    assert after.status == "complete"
    for field, value in kept.items():
        assert getattr(after, field) == value, field

    assert len(client.get(f"/batches/{batch['id']}/workflow").json()) == (
        history_before
    )


def test_every_source_but_fermenting_and_conditioning_is_refused(client, db_session):
    """Fermenting (the move) and conditioning (the record only) are the two
    statuses a batch is packaged in.

    Asserted across every other status rather than one at a time, so a future
    edit to ``BATCH_STATUS_TRANSITIONS`` cannot quietly widen this endpoint.
    The legacy ``packaging`` status is refused too: such a batch is moved to
    conditioning first, like a complete one.
    """
    for index, status in enumerate(
        ("planning", "brewing", "packaging", "complete", "archived")
    ):
        batch = create_batch(
            client, db_session, status=status, name=f"Source {index}"
        )
        response = client.post(f"/batches/{batch['id']}/package", json=FORCED)
        assert response.status_code == 400, (
            f"{status} should be refused, got {response.status_code}"
        )

        row = (
            db_session.query(models.Batches)
            .filter(models.Batches.id == batch["id"])
            .one()
        )
        assert row.status == status
        assert row.packaging_date is None, status
        assert row.package_type is None, status


def test_reopening_a_complete_batch_through_conditioning_still_works(
    client, db_session
):
    """The refusal is a redirection, not a dead end.

    Re-recording a finished batch is a deliberate step on the status endpoint
    (``complete -> conditioning``) and then a package call, rather than a side
    effect of a half-filled request. Moving the *status* that way is harmless
    -- it is the *record* that this endpoint refuses to rewrite blind.
    """
    batch = create_batch(client, db_session)
    client.post(f"/batches/{batch['id']}/package", json=FORCED)
    client.put(f"/batches/{batch['id']}/status", json={"status": "complete"})

    assert (
        client.put(
            f"/batches/{batch['id']}/status", json={"status": "conditioning"}
        ).status_code
        == 200
    )

    # The record survived both status moves untouched.
    reopened = client.get(f"/batches/{batch['id']}").json()
    assert reopened["carb_pressure_psi"] == 10.8
    assert reopened["package_type"] == "keg"
    response = client.post(f"/batches/{batch['id']}/package", json=PRIMED)
    assert response.status_code == 200, response.text

    saved = response.json()["batch"]
    assert saved["status"] == "conditioning"
    assert saved["carbonation_method"] == "priming"
    # A re-record from conditioning replaces the record wholesale, which is
    # what it is for: the forced-carbonation fields are gone on purpose.
    assert saved["carb_pressure_psi"] is None


def test_packaging_again_records_without_moving(client, db_session):
    """The second save is on a conditioning batch: a record-only write."""
    batch = create_batch(client, db_session)
    assert client.post(f"/batches/{batch['id']}/package", json=FORCED).status_code == 200

    again = client.post(
        f"/batches/{batch['id']}/package", json={**FORCED, "carb_pressure_psi": 12.0}
    )
    assert again.status_code == 200, again.text
    assert again.json()["batch"]["status"] == "conditioning"
    assert again.json()["batch"]["carb_pressure_psi"] == 12.0

    history = client.get(f"/batches/{batch['id']}/workflow").json()
    assert [e["to_status"] for e in history].count("conditioning") == 1


# ---------------------------------------------------------------------------
# packaging as the step into conditioning (2.3.0)
# ---------------------------------------------------------------------------


def _conditioning_by_status(client, db_session, today="2026-10-25"):
    """A batch moved fermenting -> conditioning with the plain status button."""
    batch = create_batch(client, db_session)
    response = client.put(
        f"/batches/{batch['id']}/status",
        json={"status": "conditioning", "today": today},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_the_plain_move_into_conditioning_needs_no_record(client, db_session):
    batch = _conditioning_by_status(client, db_session)
    assert batch["status"] == "conditioning"
    assert batch["packaging_date"] is None


def test_a_record_only_save_keeps_the_status_and_writes_no_history(client, db_session):
    batch = _conditioning_by_status(client, db_session)
    history_before = client.get(f"/batches/{batch['id']}/workflow").json()

    response = client.post(f"/batches/{batch['id']}/package", json=PRIMED)
    assert response.status_code == 200, response.text
    saved = response.json()["batch"]
    assert saved["status"] == "conditioning"
    assert saved["package_type"] == "bottles"
    assert client.get(f"/batches/{batch['id']}/workflow").json() == history_before


def test_a_record_only_save_replaces_the_automatic_start_date(client, db_session):
    """The status button dated conditioning; the brewer bottled four days
    earlier. The day the button wrote was only ever a stand-in."""
    from datetime import date as _date

    today = _date.today().isoformat()
    batch = _conditioning_by_status(client, db_session, today=today)
    assert batch["conditioning_start_date"] == today

    response = client.post(
        f"/batches/{batch['id']}/package", json={**PRIMED, "packaging_date": "2026-10-21"}
    )
    assert response.json()["batch"]["conditioning_start_date"] == "2026-10-21"


def test_a_record_only_save_keeps_a_start_date_the_brewer_typed(client, db_session):
    batch = _conditioning_by_status(client, db_session)
    typed = client.put(
        f"/batches/{batch['id']}", json={"conditioning_start_date": "2020-01-05"}
    )
    assert typed.status_code == 200, typed.text

    response = client.post(f"/batches/{batch['id']}/package", json=PRIMED)
    assert response.json()["batch"]["conditioning_start_date"] == "2020-01-05"


def test_an_empty_start_date_takes_the_packaging_date(client, db_session):
    batch = _conditioning_by_status(client, db_session)
    client.put(f"/batches/{batch['id']}", json={"conditioning_start_date": None})

    response = client.post(f"/batches/{batch['id']}/package", json=PRIMED)
    assert response.json()["batch"]["conditioning_start_date"] == "2026-10-21"


def test_the_move_writes_the_timeline_status_note(client, db_session):
    """As ``change_status`` does for every move (0076)."""
    batch = create_batch(client, db_session)
    client.post(f"/batches/{batch['id']}/package", json=FORCED)

    notes = (
        db_session.query(models.BatchAnnotation)
        .filter(models.BatchAnnotation.batch_id == batch["id"])
        .all()
    )
    assert [n.title for n in notes if n.title == "Status: conditioning"] == [
        "Status: conditioning"
    ]


def test_a_record_only_save_writes_no_status_note(client, db_session):
    batch = _conditioning_by_status(client, db_session)
    before = (
        db_session.query(models.BatchAnnotation)
        .filter(models.BatchAnnotation.batch_id == batch["id"])
        .count()
    )
    client.post(f"/batches/{batch['id']}/package", json=FORCED)
    after = (
        db_session.query(models.BatchAnnotation)
        .filter(models.BatchAnnotation.batch_id == batch["id"])
        .count()
    )
    assert after == before


def test_a_kegged_beer_has_one_temperature(client, db_session):
    """The keg temperature sent with the record is the conditioning one."""
    batch = create_batch(client, db_session)
    saved = client.post(f"/batches/{batch['id']}/package", json=FORCED).json()["batch"]
    assert saved["carb_temp_c"] == 4.0
    assert saved["conditioning_temp_c"] == 4.0


def test_a_kegged_record_without_a_temperature_takes_the_conditioning_one(
    client, db_session
):
    batch = _conditioning_by_status(client, db_session)
    client.put(f"/batches/{batch['id']}", json={"conditioning_temp_c": 3.0})

    record = {k: v for k, v in FORCED.items() if k != "carb_temp_c"}
    saved = client.post(f"/batches/{batch['id']}/package", json=record).json()["batch"]
    assert saved["carb_temp_c"] == 3.0
    assert saved["conditioning_temp_c"] == 3.0


def test_a_bottled_beer_keeps_its_two_temperatures_apart(client, db_session):
    """Bottles are primed warm and conditioned wherever the cupboard is."""
    batch = create_batch(client, db_session)
    client.post(f"/batches/{batch['id']}/package", json=PRIMED)
    saved = client.put(
        f"/batches/{batch['id']}", json={"conditioning_temp_c": 21.0}
    ).json()
    assert saved["conditioning_temp_c"] == 21.0
    assert saved["carb_temp_c"] is None


def test_packaging_an_unknown_batch_is_a_404(client):
    response = client.post("/batches/424242/package", json=FORCED)
    assert response.status_code == 404


def test_out_of_range_units_are_refused_at_the_schema(client, db_session):
    """Item 5 of the T7a review: the calculators never see a bad value.

    Each of these would otherwise reach a function that raises ``ValueError``
    and come back as a bare 500, or -- worse -- be stored and quietly make
    ``co2_volumes`` unanswerable.
    """
    batch = create_batch(client, db_session)
    url = f"/batches/{batch['id']}/package"
    base = {"packaging_date": "2026-10-21", "package_type": "keg"}

    for field, value in (
        ("carb_pressure_psi", 500.0),      # a bar value read as psi, or a typo
        ("carb_pressure_psi", -1.0),
        ("carb_temp_c", 39.2 * 2),         # Fahrenheit in a Celsius field
        ("carb_temp_c", -40.0),
        ("priming_temp_c", 68.0),          # 20 C typed as Fahrenheit
        ("packaged_volume_l", 0.0),
        ("packaged_volume_l", -5.0),
        ("priming_sugar_g", -1.0),
        ("priming_sugar_g", 50000.0),
        ("target_co2_volumes", 0.0),
        ("target_co2_volumes", 25.0),
        ("measured_og", 12.5),             # Plato in a gravity field
        ("measured_fg", 54.0),             # gravity points in a gravity field
        ("measured_abv", -1.0),
        ("measured_abv", 99.0),
    ):
        response = client.post(url, json={**base, field: value})
        assert response.status_code == 422, (
            f"{field}={value} should be refused, got {response.status_code}"
        )


def test_a_fahrenheit_keg_temperature_inside_the_window_is_accepted(client, db_session):
    """The bound is a unit trap, not a correctness claim.

    38 F is 3.3 C; typed as "38" it is a believable Celsius value and the
    schema cannot know better. Asserted so nobody later mistakes the range
    check for unit detection.
    """
    batch = create_batch(client, db_session)

    response = client.post(
        f"/batches/{batch['id']}/package",
        json={**FORCED, "carb_temp_c": 38.0},
    )
    assert response.status_code == 200, response.text


# ---------------------------------------------------------------------------
# milestone task upsert (4.2, part 3)
# ---------------------------------------------------------------------------


def test_the_two_milestone_tasks_are_created(client, db_session):
    batch = create_batch(client, db_session)

    client.post(
        f"/batches/{batch['id']}/package",
        json={**FORCED, "ready_to_drink_date": "2026-10-28"},
    )

    tasks = client.get(f"/batches/{batch['id']}/tasks").json()
    by_type = {task["milestone_type"]: task for task in tasks}
    assert by_type["keg_day"]["scheduled_date"] == "2026-10-21"
    assert by_type["keg_day"]["is_milestone"] is True
    assert by_type["ready"]["scheduled_date"] == "2026-10-28"
    assert by_type["ready"]["is_milestone"] is True


def test_an_existing_milestone_is_moved_rather_than_duplicated(client, db_session):
    """The schedule editor's row keeps its identity, notes and tick."""
    batch = create_batch(client, db_session)
    existing = client.post(
        f"/batches/{batch['id']}/tasks",
        json={
            "title": "Keg it",
            "is_milestone": True,
            "milestone_type": "keg_day",
            "scheduled_date": "2026-09-15",
            "notes": "Borrow the second keg",
        },
    ).json()

    client.post(f"/batches/{batch['id']}/package", json=FORCED)

    tasks = client.get(f"/batches/{batch['id']}/tasks").json()
    keg_days = [task for task in tasks if task["milestone_type"] == "keg_day"]
    assert len(keg_days) == 1
    assert keg_days[0]["id"] == existing["id"]
    assert keg_days[0]["scheduled_date"] == "2026-10-21"
    assert keg_days[0]["title"] == "Keg it"
    assert keg_days[0]["notes"] == "Borrow the second keg"


def test_no_ready_task_is_invented_without_a_ready_date(client, db_session):
    """No real date, no event (4.2). The calendar's fabricated dates are #400."""
    batch = create_batch(client, db_session)

    client.post(f"/batches/{batch['id']}/package", json=FORCED)

    tasks = client.get(f"/batches/{batch['id']}/tasks").json()
    assert all(task["milestone_type"] != "ready" for task in tasks)


def test_an_existing_ready_task_is_cleared_rather_than_deleted(client, db_session):
    batch = create_batch(client, db_session)
    existing = client.post(
        f"/batches/{batch['id']}/tasks",
        json={
            "title": "Ready to Drink",
            "is_milestone": True,
            "milestone_type": "ready",
            "scheduled_date": "2026-09-30",
        },
    ).json()

    client.post(f"/batches/{batch['id']}/package", json=FORCED)

    tasks = client.get(f"/batches/{batch['id']}/tasks").json()
    ready = [task for task in tasks if task["milestone_type"] == "ready"]
    assert len(ready) == 1
    assert ready[0]["id"] == existing["id"]
    assert ready[0]["scheduled_date"] is None


# ---------------------------------------------------------------------------
# the ready-to-drink suggestion: offered, never written (4.2)
# ---------------------------------------------------------------------------


def test_the_server_does_not_fill_in_a_ready_date(client, db_session):
    batch = create_batch(client, db_session)

    body = client.post(f"/batches/{batch['id']}/package", json=FORCED).json()

    assert body["batch"]["ready_to_drink_date"] is None
    # ... but it says what it would have been.
    assert body["suggested_ready_to_drink_date"] == "2026-10-28"


def test_the_suggestion_follows_the_method(client, db_session):
    """Forced is 7 days, priming is 14 (4.2)."""
    forced_batch = create_batch(client, db_session, name="Forced Recipe")
    primed_batch = create_batch(client, db_session, name="Primed Recipe")

    forced = client.post(
        f"/batches/{forced_batch['id']}/package", json=FORCED
    ).json()
    primed = client.post(
        f"/batches/{primed_batch['id']}/package", json=PRIMED
    ).json()

    assert forced["suggested_ready_to_drink_date"] == "2026-10-28"
    assert primed["suggested_ready_to_drink_date"] == "2026-11-04"


def test_a_still_beer_gets_no_suggestion(client, db_session):
    batch = create_batch(client, db_session)

    body = client.post(
        f"/batches/{batch['id']}/package",
        json={
            "packaging_date": "2026-10-21",
            "package_type": "bottles",
            "carbonation_method": "none",
        },
    ).json()

    assert body["suggested_ready_to_drink_date"] is None


def test_a_sent_ready_date_is_stored_as_sent(client, db_session):
    batch = create_batch(client, db_session)

    body = client.post(
        f"/batches/{batch['id']}/package",
        json={**FORCED, "ready_to_drink_date": "2026-12-24"},
    ).json()

    assert body["batch"]["ready_to_drink_date"] == "2026-12-24"
    # The suggestion is reported alongside, not substituted for it.
    assert body["suggested_ready_to_drink_date"] == "2026-10-28"


def test_the_day_offsets_are_readable(client):
    """So the packaging sheet does not hardcode its own 7 and 14."""
    response = client.get("/batches/package-defaults")
    assert response.status_code == 200, response.text
    assert response.json()["ready_to_drink_days"] == {
        "forced": 7,
        "priming": 14,
        "none": None,
    }


# ---------------------------------------------------------------------------
# #399: the status write path
# ---------------------------------------------------------------------------


def test_put_batches_id_refuses_status(client, db_session):
    """The unvalidated write path, closed.

    Before this, ``update_batch``'s bare ``setattr`` loop let any caller set
    any status with no state-machine check and no history row.
    """
    batch = create_batch(client, db_session, status="fermenting")

    response = client.put(f"/batches/{batch['id']}", json={"status": "packaging"})
    assert response.status_code == 422, response.text
    assert "/batches/{id}/status" in response.text

    row = (
        db_session.query(models.Batches)
        .filter(models.Batches.id == batch["id"])
        .one()
    )
    assert row.status == "fermenting"


def test_put_batches_id_refuses_status_even_alongside_valid_fields(
    client, db_session
):
    """The whole request is refused, so nothing is half-applied."""
    batch = create_batch(client, db_session, status="fermenting")

    response = client.put(
        f"/batches/{batch['id']}",
        json={"status": "conditioning", "batch_name": "Renamed"},
    )
    assert response.status_code == 422, response.text

    row = (
        db_session.query(models.Batches)
        .filter(models.Batches.id == batch["id"])
        .one()
    )
    assert row.batch_name == "Packaging Batch"
    assert row.status == "fermenting"


def test_put_batches_id_still_updates_everything_else(client, db_session):
    """The fix must not break the field editor, which is the common case."""
    batch = create_batch(client, db_session, status="fermenting")

    response = client.put(
        f"/batches/{batch['id']}",
        json={"batch_name": "Renamed", "batch_size": 21.0, "brewer": "Alice"},
    )
    assert response.status_code == 200, response.text
    saved = response.json()

    assert saved["batch_name"] == "Renamed"
    assert saved["batch_size"] == 21.0
    assert saved["brewer"] == "Alice"
    assert saved["status"] == "fermenting"


def test_an_explicit_null_status_is_refused_rather_than_crashing(client, db_session):
    """``status: null`` was a 500 before this, not a no-op.

    ``exclude_unset`` keeps an explicit null in the payload, so the ``setattr``
    loop wrote NULL into a ``nullable=False`` column and the request came back
    as an unhandled integrity error. It is now the same 422 as any other
    attempt to set status here.
    """
    batch = create_batch(client, db_session, status="fermenting")

    response = client.put(
        f"/batches/{batch['id']}", json={"status": None, "batch_name": "Renamed"}
    )
    assert response.status_code == 422, response.text

    row = (
        db_session.query(models.Batches)
        .filter(models.Batches.id == batch["id"])
        .one()
    )
    assert row.status == "fermenting"
    assert row.batch_name == "Packaging Batch"


def test_the_status_endpoint_remains_the_one_status_path(client, db_session):
    batch = create_batch(client, db_session, status="fermenting")

    response = client.put(
        f"/batches/{batch['id']}/status", json={"status": "conditioning"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "conditioning"

    history = client.get(f"/batches/{batch['id']}/workflow").json()
    assert ("fermenting", "conditioning") in [
        (entry["from_status"], entry["to_status"]) for entry in history
    ]


def test_the_status_endpoint_still_refuses_the_invalid_jump(client, db_session):
    """``fermenting -> packaging`` is not in the transitions map, and now there
    is no way round it."""
    batch = create_batch(client, db_session, status="fermenting")

    response = client.put(
        f"/batches/{batch['id']}/status", json={"status": "packaging"}
    )
    assert response.status_code == 400, response.text


def test_batch_create_still_accepts_a_status(client, db_session):
    """Only the *update* path is closed. Creating a batch at a given status is
    how the Brewfather import and the duplicate action work."""
    batch = create_batch(client, db_session, status="conditioning")
    assert batch["status"] == "conditioning"
