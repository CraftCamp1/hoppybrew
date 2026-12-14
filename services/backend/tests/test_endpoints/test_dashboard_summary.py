"""``GET /dashboard/summary`` end to end (rules: ``test_modules/test_dashboard_summary_rules``).

The owner's rule of 7 Dec 2026 is the headline: complete and archived batches
never appear as cards or rows on the dashboard, but still count in the
year-to-date figures.
"""

from datetime import date, datetime, timedelta, timezone

import pytest

import Database.Models as models
from Database.Models.fermentation_readings import utcnow
from Database.timestamps import utc_now


def _recipe(db, name, og=1.060, fg=1.015):
    recipe = models.Recipes(name=name, og=og, fg=fg)
    db.add(recipe)
    db.commit()
    return recipe


def _batch(db, name, status, brew_date, size=50.0, **kw):
    recipe = _recipe(db, f"{name} recipe")
    batch = models.Batches(
        batch_name=name,
        batch_number=1,
        batch_size=size,
        brewer="Test",
        brew_date=brew_date,
        status=status,
        recipe_id=recipe.id,
        **kw,
    )
    db.add(batch)
    db.commit()
    return batch


def _profile(db):
    profile = models.FermentationProfiles(name="Test plan")
    db.add(profile)
    db.commit()
    db.add_all(
        [
            models.FermentationSteps(
                fermentation_profile_id=profile.id, step_order=1, name="Primary",
                step_type="primary", temperature=18, duration_days=4, ramp_days=0,
            ),
            models.FermentationSteps(
                fermentation_profile_id=profile.id, step_order=2, name="Free rise",
                step_type="primary", temperature=20, duration_days=1, ramp_days=1,
            ),
        ]
    )
    db.commit()
    return profile


def test_summary_lists_only_ongoing_batches(client, db_session):
    today = date.today()
    this_year = datetime(today.year, 1, 15)
    _batch(db_session, "Fermenting now", "fermenting", this_year)
    _batch(db_session, "Being planned", "planning", utc_now() + timedelta(days=7))
    _batch(db_session, "Finished ale", "complete", this_year, size=20.0)
    _batch(db_session, "Old archive", "archived", this_year, size=30.0)

    response = client.get("/dashboard/summary", params={"today": today.isoformat()})
    assert response.status_code == 200, response.text
    body = response.json()

    listed = [b["name"] for lane in body["pipeline"] for b in lane["batches"]]
    assert sorted(listed) == ["Being planned", "Fermenting now"]
    text = response.text
    assert "Finished ale" not in text
    assert "Old archive" not in text
    # ... yet they count in the year-to-date figures.
    assert body["figures"]["batches_ytd"] == 3
    assert body["figures"]["litres_ytd"] == 100.0
    assert body["counts"]["batches"] == 4
    assert body["today"] == today.isoformat()


def test_summary_shows_a_live_vessel_against_its_plan(client, db_session):
    now = utcnow()
    pitched = now - timedelta(days=1)
    profile = _profile(db_session)
    batch = _batch(
        db_session, "Autumn's Amber", "fermenting", utc_now() - timedelta(days=2),
        measured_og=1.060, fermentation_profile_id=profile.id, fermentation_started_at=pitched,
    )
    device = models.Device(
        name="iSpindel 1 · FermZilla A", device_type="ispindel", is_active=True,
        batch_id=batch.id, last_seen_at=now - timedelta(minutes=5),
    )
    db_session.add(device)
    db_session.commit()
    db_session.add_all(
        [
            models.FermentationReadings(
                batch_id=batch.id, device_id=device.id, source="device",
                timestamp=now - timedelta(minutes=20), gravity=1.052, temperature=18.2,
                raw={"angle": 58.0, "battery": 4.1, "interval": 900},
            ),
            models.FermentationReadings(
                batch_id=batch.id, device_id=device.id, source="device",
                timestamp=now - timedelta(minutes=5), gravity=1.051, temperature=20.5,
                raw={"angle": 57.6, "battery": 3.5, "interval": 900},
            ),
        ]
    )
    db_session.add(models.BatchTask(batch_id=batch.id, title="Dry Hop", is_milestone=True,
                                    milestone_type="dry_hop",
                                    scheduled_date=date.today() + timedelta(days=5)))
    db_session.add(models.BatchTask(batch_id=batch.id, title="Cleanup Day",
                                    scheduled_date=date.today() - timedelta(days=1)))
    db_session.commit()

    body = client.get("/dashboard/summary").json()

    [vessel] = body["vessels"]
    assert vessel["device_name"] == "iSpindel 1 · FermZilla A"
    assert vessel["step"]["name"] == "Primary"
    assert vessel["gravity"] == 1.051
    assert vessel["og_source"] == "measured"
    assert vessel["attenuation_pct"] == 15.0
    assert vessel["battery_low"] is True
    assert len(vessel["series"]) == 2

    found = {item["kind"] for item in body["attention"]}
    assert {"temperature_off_plan", "battery_low", "task_overdue"} <= found
    off = next(i for i in body["attention"] if i["kind"] == "temperature_off_plan")
    assert off["link"] == f"/batches/{batch.id}"
    # Critical before warning before info.
    order = {"critical": 0, "warning": 1, "info": 2}
    severities = [order[i["severity"]] for i in body["attention"]]
    assert severities == sorted(severities)

    assert [u["title"] for u in body["upcoming"]] == ["Dry Hop"]
    assert body["system"]["devices_assigned"] == 1
    assert body["system"]["devices_reporting"] == 1


def test_a_device_on_an_archived_batch_is_not_a_vessel(client, db_session):
    batch = _batch(db_session, "Long gone", "archived", datetime(2024, 1, 1))
    db_session.add(models.Device(name="Forgotten", device_type="ispindel", is_active=True,
                                 batch_id=batch.id, last_seen_at=datetime(2024, 2, 1, tzinfo=timezone.utc)))
    db_session.commit()

    body = client.get("/dashboard/summary").json()
    assert body["vessels"] == []
    assert not [i for i in body["attention"] if i["kind"] == "device_quiet"]


def test_empty_install_has_no_attention_and_no_invented_figures(client):
    body = client.get("/dashboard/summary").json()
    assert body["attention"] == []
    assert body["vessels"] == []
    assert body["counts"] == {"recipes": 0, "batches": 0}
    assert body["figures"]["next_ready"] is None
    assert body["figures"]["og"]["mean_delta"] is None
    assert body["figures"]["efficiency"] == {"sample_size": 0, "mean_pct": None, "source": "none"}
    assert body["system"]["ntfy"]["configured"] is False


def test_efficiency_is_the_brewhouse_efficiency_the_brews_measured(client, db_session):
    """The figure is each batch's ``brew_losses`` (#457), not a second formula."""
    batch = _batch(db_session, "Measured", "complete", date(2026, 11, 1),
                   measured_og=1.050, fermenter_volume_l=23.0)
    db_session.add(
        models.RecipeFermentable(
            recipe_id=batch.recipe_id, name="Pale Malt", type="Grain",
            amount=5.0, potential=1.0368, yield_=80.0,
        )
    )
    # An OG without a fermenter volume measures nothing.
    _batch(db_session, "No volume", "complete", date(2026, 10, 1), measured_og=1.048)
    db_session.commit()

    figure = client.get("/dashboard/summary").json()["figures"]["efficiency"]

    expected = client.get(f"/batches/{batch.id}").json()["brew_losses"]["brewhouse_efficiency"]
    assert expected["status"] == "recorded"
    assert figure == {"sample_size": 1, "mean_pct": expected["pct"], "source": "measured"}
    # 50 points x 23 L over 5 kg of 80 % malt: the textbook figure.
    assert figure["mean_pct"] == pytest.approx(50 * 23.0 / (5.0 * 36.8 * 8.3454) * 100, abs=0.05)
