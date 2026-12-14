"""``as_brewed`` on the batch response, and the chart's ABV from the measured OG."""

import Database.Models as models
from tests.test_endpoints.test_batch_brew_volumes import create_batch


def test_a_batch_carries_its_as_brewed_figures(client, db_session):
    batch = create_batch(client, db_session, name="As Brewed Recipe")
    recipe = db_session.get(models.Recipes, batch["recipe_id"])
    recipe.og, recipe.fg, recipe.ibu = 1.050, 1.010, 40.0
    db_batch = db_session.get(models.Batches, batch["id"])
    db_batch.measured_og = 1.060
    # The test recipe's malt has no colour; give the batch's copy one.
    rows = list(db_batch.inventory_fermentables) or list(recipe.fermentables)
    for row in rows:
        row.color = 3.0
    db_session.commit()

    response = client.put(f"/batches/{batch['id']}", json={"fermenter_volume_l": 20.0})

    assert response.status_code == 200, response.text
    as_brewed = response.json()["as_brewed"]
    rows = {row["key"]: row for row in as_brewed["figures"]}
    assert as_brewed["basis"] == "fermenter"
    assert rows["fg"]["value"] == 1.012
    assert rows["fg"]["status"] == "expected"
    assert rows["ibu"]["value"] > 40
    assert rows["colour"]["value"] is not None

    listed = {b["id"]: b for b in client.get("/batches").json()}
    assert listed[batch["id"]]["as_brewed"] == as_brewed


def test_the_chart_runs_abv_from_the_measured_og(client, db_session):
    from tests.test_endpoints.test_fermentation_readings import create_test_batch
    from datetime import datetime, timezone

    batch = create_test_batch(client, db_session)  # recipe OG 1.048
    db_batch = db_session.get(models.Batches, batch["id"])
    db_batch.measured_og = 1.056
    db_session.add(models.FermentationReadings(
        batch_id=batch["id"], source="manual",
        timestamp=datetime(2026, 12, 8, 10, tzinfo=timezone.utc), gravity=1.016,
    ))
    db_session.commit()

    chart = client.get(f"/batches/{batch['id']}/fermentation/chart-data").json()

    assert chart["abv"][-1] == 5.25
