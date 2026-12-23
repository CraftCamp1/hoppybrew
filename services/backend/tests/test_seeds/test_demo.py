"""The demo data seed (release phase 3, plan section 3 point 8).

Seed into the test database, check every page's main API call has something
to show, remove it, check the database is exactly as before. Plus the startup
hook: off by default, only on a database without recipes.
"""

import re
from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import inspect, text

import Database.Models as models
from conftest import engine
from modules import install_state
from seeds import demo
from seeds.__main__ import main as seeds_main

BACKEND = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 6, 15, 12, 0, tzinfo=timezone.utc)


def _row_counts():
    with engine.connect() as connection:
        return {
            table: connection.execute(text(f'SELECT COUNT(*) FROM "{table}"')).scalar()
            for table in inspect(connection).get_table_names()
        }


def _seed(db_session, capsys=None):
    made = demo.seed_demo(db_session, now=NOW, announce=lambda _text: None)
    return made


# Each page's main read, and what it must hold after the seed.
PAGE_READS = [
    "/recipes",
    "/batches",
    "/devices",
    "/suppliers",
    "/supplier-products",
    "/beer-styles",
    "/style-guideline-sources",
    "/equipment-profiles",
    "/water-profiles",
    "/fermentation-profiles",
    "/inventory/items",
    "/inventory/transactions",
    "/inventory/wanted",
    "/inventory/wanted?status=received",
]


def _non_empty(body):
    if isinstance(body, list):
        return len(body) > 0
    if isinstance(body, dict):
        for key in ("items", "results", "data", "products", "recipes", "batches"):
            if isinstance(body.get(key), list):
                return len(body[key]) > 0
        return bool(body)
    return bool(body)


def test_seed_fills_every_page_and_remove_puts_the_database_back(client, db_session):
    before = _row_counts()

    made = _seed(db_session)
    assert made["recipes"] == 11
    assert made["batches"] == 7
    assert made["readings"] > 100
    assert made["products"] == 15
    assert made["orders"] == 2

    for path in PAGE_READS:
        response = client.get(path)
        assert response.status_code == 200, (path, response.text[:200])
        assert _non_empty(response.json()), f"{path} is empty after the demo seed"

    # /users needs a signed-in admin even in the suite; the rows are enough.
    assert db_session.query(models.Users).count() == 2

    spending = client.get("/inventory/spending").json()
    assert spending, "Spending has nothing to show"

    # The products page's category tree (#787): every demo product is in
    # it, so "All products" and the categories add up to the 15 listed.
    taxonomy = client.get("/supplier-products/stats").json()["taxonomy"]
    assert taxonomy["total"] == 15
    assert sum(c["count"] for c in taxonomy["categories"]) == 15

    fermenting = (
        db_session.query(models.Batches)
        .filter(models.Batches.status == "fermenting")
        .one()
    )
    readings = client.get(f"/batches/{fermenting.id}/fermentation/readings")
    assert readings.status_code == 200
    assert _non_empty(readings.json())

    removed = demo.remove_demo(db_session)
    assert removed["recipes"] == 11 and removed["batches"] == 7
    # Exactly as before, except the one install-state row that remembers the
    # demo was seeded here (it stays, so a restart does not seed it again).
    after = _row_counts()
    assert after.pop("app_settings") == before.pop("app_settings") + 1
    assert after == before
    assert install_state.get_marker(db_session, install_state.DEMO_SEEDED)


def test_every_phase_has_a_batch_and_dates_follow_today(db_session):
    _seed(db_session)
    batches = (
        db_session.query(models.Batches)
        .filter(models.Batches.batch_name.startswith(demo.DEMO_PREFIX))
        .all()
    )
    assert {b.status for b in batches} == {
        "planning", "brewing", "fermenting", "conditioning", "complete",
    }
    # Packaging is the step into conditioning: one batch conditions in kegs,
    # one in bottles, each with its packaging record.
    # (The cider conditions in a keg too; it has its own test below.)
    conditioning = [b for b in batches if b.status == "conditioning"]
    assert sorted(
        b.package_type for b in conditioning if b.beverage_type == "beer"
    ) == ["bottles", "keg"]
    for batch in conditioning:
        assert batch.packaging_date == batch.conditioning_start_date
    complete = next(b for b in batches if b.status == "complete")
    assert complete.taste_rating and complete.taste_notes
    # Tasted three times since it was packaged, never in the future.
    dates = sorted(t.tasted_at for t in complete.tastings)
    assert len(dates) == 3 and dates[-1] < NOW
    assert dates[0].date() > complete.packaging_date
    brewing = next(b for b in batches if b.status == "brewing")
    brew_date = brewing.brew_date
    if brew_date.tzinfo is None:
        brew_date = brew_date.replace(tzinfo=timezone.utc)
    assert abs((brew_date - NOW).total_seconds()) < 60


# The batch page's workflow strip dates each phase like
# composables/useBatchPhase.ts phaseStartDate: the column where one exists,
# else the latest history row into the phase, else (planning only) created_at.
_PHASE_COLUMN = {
    "brewing": "brew_date",
    "conditioning": "conditioning_start_date",
}
_PHASES = ["planning", "brewing", "fermenting", "conditioning", "complete"]


def _calendar_day(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).date()
    return value


def _phase_start(batch, phase, history):
    column = _PHASE_COLUMN.get(phase)
    if column and getattr(batch, column) is not None:
        return _calendar_day(getattr(batch, column))
    rows = [h.changed_at for h in history if h.to_status == phase]
    if rows:
        return _calendar_day(max(rows))
    if phase == "planning":
        return _calendar_day(batch.created_at)
    return None


def test_every_batch_shows_its_phases_in_date_order(db_session):
    """Planning before brewing before fermenting...: the owner's look at the
    first version showed "Planning 13/12" after "Brewing 09/12"."""
    _seed(db_session)
    batches = (
        db_session.query(models.Batches)
        .filter(models.Batches.batch_name.startswith(demo.DEMO_PREFIX))
        .all()
    )
    today = NOW.date()
    for batch in batches:
        history = (
            db_session.query(models.BatchWorkflowHistory)
            .filter(models.BatchWorkflowHistory.batch_id == batch.id)
            .order_by(models.BatchWorkflowHistory.changed_at)
            .all()
        )
        reached = _PHASES[: _PHASES.index(batch.status) + 1]
        dates = [_phase_start(batch, phase, history) for phase in reached]
        assert None not in dates, (batch.batch_name, dates)
        assert dates == sorted(dates), (batch.batch_name, list(zip(reached, dates)))
        # Nothing it has reached lies in the future; the planning batch's brew
        # day (not reached yet) does.
        assert all(d <= today for d in dates), (batch.batch_name, dates)
        # The history walks the same path, one phase after the other.
        assert [h.to_status for h in history] == reached, batch.batch_name
        assert [h.from_status for h in history] == [None] + reached[:-1]
    planning = next(b for b in batches if b.status == "planning")
    assert _calendar_day(planning.brew_date) > today


# ---------------------------------------------------------------------------
# the cider
# ---------------------------------------------------------------------------


def test_the_demo_has_one_cider_recipe_and_one_cider_batch(client, db_session):
    _seed(db_session)

    recipes = client.get("/recipes?beverage_type=cider").json()
    assert [r["name"] for r in recipes] == ["[Demo] Medium Apple Cider"]
    recipe = client.get(f"/recipes/{recipes[0]['id']}").json()
    assert recipe["beverage_type"] == "cider"
    # Juice and sugar, no hops; a nutrient; the must treated, the cider stabilised.
    assert [f["type"] for f in recipe["fermentables"]] == ["Juice", "Sugar"]
    assert recipe["fermentables"][0]["amount_is_weight"] is False
    assert recipe["hops"] == []
    uses = {(m["name"], m["use"]) for m in recipe["miscs"]}
    assert ("Yeast nutrient (for juice)", "Must") in uses
    assert ("Campden (potassium metabisulphite, E224)", "Must") in uses
    assert ("Potassium sorbate (E202)", "Stabilise") in uses
    assert ("Campden (potassium metabisulphite, E224)", "Stabilise") in uses
    # The estimate is the must's: about 1.054, fermented dry.
    assert recipe["est_og"] == pytest.approx(1.0544, abs=0.0005)
    assert recipe["est_fg"] == 1.0
    assert recipe["est_abv"] == pytest.approx(7.1, abs=0.1)
    # A cider style of the demo's own table, and only ciders are offered it.
    assert recipe["style"]["name"] == "Apple Cider"
    cider_styles = client.get("/beer-styles?beverage_type=cider").json()
    assert [s["name"] for s in cider_styles] == ["Apple Cider"]

    batches = client.get("/batches?beverage_type=cider").json()
    assert [b["batch_name"] for b in batches] == ["[Demo] Medium Apple Cider #1"]
    batch = client.get(f"/batches/{batches[0]['id']}").json()
    assert batch["beverage_type"] == "cider"
    assert batch["status"] == "conditioning" and batch["package_type"] == "keg"
    assert [keg["volume_l"] for keg in batch["kegs"]] == [19.0]

    # Every cider step is recorded, in the order it was done.
    steps = client.get(f"/batches/{batch['id']}/steps").json()
    assert [s["step_key"] for s in steps] == [
        "prepare_must", "treat_must", "pitch", "stabilise", "back_sweeten",
    ]
    assert [s["wait_hours"] for s in steps] == [None, 24.0, None, 24.0, None]
    # Both waits are long over: their tasks are ticked off, nothing is overdue.
    tasks = db_session.query(models.BatchTask).filter(
        models.BatchTask.batch_id == batch["id"]
    ).all()
    assert len(tasks) == 2 and all(task.completed_at is not None for task in tasks)
    assert all(task.scheduled_date <= NOW.date() for task in tasks)

    # Stabilised with sorbate, sweetened with juice: no warning, two ABVs.
    finishing = batch["finishing"]
    assert finishing["stabilised"] is True and finishing["sorbate"] is True
    assert finishing["back_sweetened"] is True
    assert finishing["sweeteners"] == [{
        "id": finishing["sweeteners"][0]["id"], "name": "Apple juice (fresh pressed)",
        "amount": 1.5, "unit": "L", "fermentable": True,
    }]
    assert finishing["refermentation_risk"] is False and finishing["warning"] is None
    assert finishing["fermented_abv"] == 7.09
    assert finishing["final_abv"] == 6.54
    assert batch["measured_abv"] == 6.54
    labels = [row["label"] for row in batch["as_brewed"]["figures"]]
    assert "Fermented ABV" in labels and "Final ABV" in labels

    # It fermented under an airlock: gravity readings by hand, none of
    # pressure until it was in the keg.
    readings = client.get(f"/batches/{batch['id']}/fermentation/readings").json()
    kegged = datetime.fromisoformat(f"{batch['packaging_date']}T00:00:00+00:00")
    fermenting = [
        r for r in readings
        if datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00")) < kegged
    ]
    assert len(fermenting) >= 10
    assert all(r["pressure_bar"] is None and r["gravity"] for r in fermenting)
    assert all(r["source"] == "manual" for r in readings)
    assert fermenting[0]["gravity"] > fermenting[-1]["gravity"]

    # The dashboard counts by type once there are two, and its board of
    # batches in progress says which each is.
    summary = client.get("/dashboard/summary").json()
    assert {entry["beverage_type"] for entry in summary["figures"]["by_type"]} == {"beer", "cider"}
    in_progress = {
        b["name"]: b["beverage_type"] for lane in summary["pipeline"] for b in lane["batches"]
    }
    assert in_progress["[Demo] Medium Apple Cider #1"] == "cider"
    assert sorted(in_progress.values()) == ["beer"] * 5 + ["cider"]


# Ids of rows made in another run differ, and so does the time a row was
# written; nothing else about a beer may.
_RUN_KEYS = {
    "id", "recipe_id", "batch_id", "owner_id", "equipment_id", "style_id",
    "origin_recipe_id", "guideline_source_id", "water_profile_id",
    "source_water_profile_id", "target_water_profile_id",
    "fermentation_profile_id", "stock_item_id", "created_at", "updated_at",
}


def _without_run_keys(value):
    if isinstance(value, dict):
        return {k: _without_run_keys(v) for k, v in value.items() if k not in _RUN_KEYS}
    if isinstance(value, list):
        return [_without_run_keys(v) for v in value]
    return value


def test_the_cider_leaves_the_demo_beers_as_they_were(client, db_session, monkeypatch):
    """Seeded with and without the cider, the beers read the same through the API."""

    def beers():
        return (
            _without_run_keys(client.get("/batches?beverage_type=beer").json()),
            _without_run_keys(client.get("/recipes?beverage_type=beer").json()),
        )

    _seed(db_session)
    with_cider = beers()
    demo.remove_demo(db_session)
    db_session.expire_all()

    monkeypatch.setattr(demo, "_seed_cider", lambda db, styles, owner_id, now: (None, None))
    _seed(db_session)
    without_cider = beers()

    assert len(with_cider[0]) == 6 and len(with_cider[1]) == 10
    assert with_cider == without_cider


def test_the_ispindel_curve_goes_through_the_ingest_code(db_session):
    _seed(db_session)
    device = db_session.query(models.Device).filter(models.Device.name == demo.DEVICE_NAME).one()
    readings = (
        db_session.query(models.FermentationReadings)
        .filter(models.FermentationReadings.device_id == device.id)
        .order_by(models.FermentationReadings.timestamp)
        .all()
    )
    assert readings[0].source == "device"
    # The calibration corrected the device's own (high) gravity.
    assert readings[0].raw.get("calibrated") is True
    assert readings[0].raw["gravity_received"] > readings[0].gravity
    # A fermentation: gravity falls, and ends near the finishing gravity.
    assert readings[0].gravity > readings[-1].gravity + 0.03
    # Reporting recently, so the "device quiet" rule has nothing to say.
    last_seen = device.last_seen_at
    if last_seen.tzinfo is None:
        last_seen = last_seen.replace(tzinfo=timezone.utc)
    assert (NOW - last_seen).total_seconds() < 3600


def test_demo_users_get_passwords_from_env_or_printed_once(db_session, monkeypatch):
    from auth import verify_password

    monkeypatch.setenv("HOPPYBREW_DEMO_BREWER_PASSWORD", "brewer-from-env-123")
    monkeypatch.delenv("HOPPYBREW_DEMO_VIEWER_PASSWORD", raising=False)
    said = []
    demo.seed_demo(db_session, now=NOW, announce=said.append)

    brewer = db_session.query(models.Users).filter(models.Users.username == "demo-brewer").one()
    viewer = db_session.query(models.Users).filter(models.Users.username == "demo-viewer").one()
    assert verify_password("brewer-from-env-123", brewer.hashed_password)
    assert len(said) == 1
    banner = said[0]
    assert "brewer-from-env-123" not in banner  # an env password is never echoed
    generated = re.search(r"demo-viewer\s+\(viewer\)\s+password: (\S+)", banner).group(1)
    assert verify_password(generated, viewer.hashed_password)
    assert brewer.role.value == "brewer" and viewer.role.value == "viewer"


def test_remove_leaves_the_brewers_own_data_alone(db_session):
    own = models.Recipes(name="My own pale ale", version=1, type="All Grain", batch_size=20)
    db_session.add(own)
    db_session.commit()
    _seed(db_session)
    demo_style = db_session.query(models.BeerStyle).first()
    own.style_id = demo_style.id
    db_session.commit()

    demo.remove_demo(db_session)

    db_session.expire_all()
    kept = db_session.query(models.Recipes).one()
    assert kept.name == "My own pale ale"
    assert kept.style_id is None
    assert db_session.query(models.BeerStyle).count() == 0


def test_the_cli_seeds_refuses_twice_and_removes(db_session, capsys):
    from conftest import SessionLocal

    assert seeds_main(["demo"], session_factory=SessionLocal) == 0
    assert "seeded" in capsys.readouterr().out
    assert seeds_main(["demo"], session_factory=SessionLocal) == 0
    assert "already there" in capsys.readouterr().out
    assert seeds_main(["demo", "--remove"], session_factory=SessionLocal) == 0
    assert "removed" in capsys.readouterr().out
    assert db_session.query(models.Recipes).count() == 0


# ---------------------------------------------------------------------------
# first boot
# ---------------------------------------------------------------------------


def test_first_boot_does_nothing_without_the_flag(db_session, monkeypatch):
    monkeypatch.delenv(demo.DEMO_FLAG_ENV, raising=False)
    assert demo.seed_on_first_boot(db_session) is None
    assert db_session.query(models.Recipes).count() == 0


def test_first_boot_seeds_an_empty_database_with_the_flag(db_session, monkeypatch, capsys):
    monkeypatch.setenv(demo.DEMO_FLAG_ENV, "true")
    made = demo.seed_on_first_boot(db_session)
    assert made and made["recipes"] == 11
    assert "demo-brewer" in capsys.readouterr().err  # container output, not the log file


def test_first_boot_never_touches_a_database_with_recipes(db_session, monkeypatch):
    db_session.add(models.Recipes(name="Somebody's real recipe", version=1, batch_size=20))
    db_session.commit()
    monkeypatch.setenv(demo.DEMO_FLAG_ENV, "true")
    assert demo.seed_on_first_boot(db_session) is None
    assert db_session.query(models.Recipes).count() == 1
    assert db_session.query(models.Users).count() == 0


def test_first_boot_seeds_once_and_a_restart_after_remove_does_not_reseed(
    db_session, monkeypatch, capsys
):
    """Seed, remove, restart with the flag still on: nothing comes back."""
    from auth import get_password_hash

    monkeypatch.setenv(demo.DEMO_FLAG_ENV, "true")
    assert demo.seed_on_first_boot(db_session)["recipes"] == 11
    capsys.readouterr()

    demo.remove_demo(db_session)
    db_session.expire_all()
    assert db_session.query(models.Recipes).count() == 0
    assert db_session.query(models.Users).count() == 0

    # "Restart": the same hook, on the same database, flag still true.
    assert demo.seed_on_first_boot(db_session) is None
    assert db_session.query(models.Recipes).count() == 0
    assert db_session.query(models.Users).count() == 0  # no new demo logins
    assert "demo-brewer" not in capsys.readouterr().err

    # ...and again with the brewer's own (non-demo) account present.
    db_session.add(models.Users(
        username="brewer", email="brewer@example.com",
        hashed_password=get_password_hash("x" * 12),
    ))
    db_session.commit()
    assert demo.seed_on_first_boot(db_session) is None
    assert db_session.query(models.Recipes).count() == 0


def test_the_marker_is_only_set_by_seeding(db_session, monkeypatch):
    monkeypatch.setenv(demo.DEMO_FLAG_ENV, "false")
    assert demo.seed_on_first_boot(db_session) is None
    assert install_state.get_marker(db_session, install_state.DEMO_SEEDED) is None
    _seed(db_session)
    assert install_state.get_marker(db_session, install_state.DEMO_SEEDED)


def test_a_demo_seeded_before_the_marker_is_recorded_and_not_reseeded(db_session, monkeypatch):
    """A 2.0.0 install with the demo still in it: the first start records it."""
    _seed(db_session)
    db_session.query(models.AppSettings).filter(
        models.AppSettings.id == install_state.INSTALL_STATE_ID
    ).delete()
    db_session.commit()
    monkeypatch.setenv(demo.DEMO_FLAG_ENV, "true")

    assert demo.seed_on_first_boot(db_session) is None
    assert install_state.get_marker(db_session, install_state.DEMO_SEEDED)
    demo.remove_demo(db_session)
    assert demo.seed_on_first_boot(db_session) is None
    assert db_session.query(models.Recipes).count() == 0


def test_remove_after_restart_is_still_exact(db_session, monkeypatch):
    """--remove takes only demo rows, also when the marker blocks a reseed."""
    own = models.Recipes(name="My own stout", version=1, type="All Grain", batch_size=20)
    monkeypatch.setenv(demo.DEMO_FLAG_ENV, "true")
    assert demo.seed_on_first_boot(db_session)
    db_session.add(own)
    db_session.commit()
    before_remove = _row_counts()

    removed = demo.remove_demo(db_session)
    assert demo.seed_on_first_boot(db_session) is None
    db_session.expire_all()
    assert [r.name for r in db_session.query(models.Recipes).all()] == ["My own stout"]
    after = _row_counts()
    assert removed["recipes"] == 11 and removed["users"] == 2
    assert after["app_settings"] == before_remove["app_settings"]
    # A second --remove finds nothing.
    assert all(count == 0 for count in demo.remove_demo(db_session).values())


def test_the_preferences_endpoint_cannot_touch_the_marker(client, db_session):
    _seed(db_session)
    assert client.put("/settings", json={"currency": "EUR"}).status_code == 200
    assert client.get("/settings").json() == {"currency": "EUR"}
    db_session.expire_all()
    assert install_state.get_marker(db_session, install_state.DEMO_SEEDED)


@pytest.mark.parametrize(
    "path",
    ["seeds/demo.py", "seeds/demo_styles.py"],
)
def test_demo_files_hold_no_personal_data(path):
    source = (BACKEND / path).read_text(encoding="utf-8")
    assert not re.search(
        r"bordoy|asbj|asbo\b|192\.168\.|\.ts\.net|mimir|brouwland|maroma|farm[aá]rik",
        source,
        re.IGNORECASE,
    )
    # Web addresses only on the reserved example.com domain.
    for host in re.findall(r"https?://([^/\s\"']+)", source):
        assert host.endswith("example.com"), host
