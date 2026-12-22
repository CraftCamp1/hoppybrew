"""The starter ingredient library a brand-new database gets (release 2.1.0).

``0095_starter_library`` runs ``seeds.starter_library.seed_fresh_database``
once. These tests run the shipped migration body on the SQLite test engine
(through Alembic's operations proxy, as ``test_seed_catalog_migration`` does)
and the seeder itself: it fills an empty database, leaves one that is in use
alone, does not bring a deleted entry back, sits under the demo data without a
clash and survives ``python -m seeds demo --remove``. The PostgreSQL proof --
the whole chain on a fresh server, a second start, an upgrade of a database in
use -- is ``tests/test_migrations/test_starter_library_postgres.py``.
"""

from __future__ import annotations

import asyncio
import importlib.util
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import FastAPI

import Database.Models as models
import main
from Database.Models.users import UserRole, Users
from modules.colour import EBC_PER_SRM
from seeds import demo, starter_library
from seeds import starter_library_data as data
from seeds.__main__ import main as seeds_main

MIGRATION_PATH = (
    Path(__file__).resolve().parents[2] / "migrations" / "versions" / "0095_starter_library.py"
)

# 24 fermentables and 6 miscs for beer, and the cider entries beside them: three
# juices, a concentrate, honey and three sweeteners; six additives.
EXPECTED = {"fermentables": 32, "hops": 20, "yeasts": 10, "miscs": 12, "yeast_strains": 10}

LIBRARY_MODELS = {
    "fermentables": models.LibraryFermentable,
    "hops": models.LibraryHop,
    "yeasts": models.LibraryYeast,
    "miscs": models.LibraryMisc,
    "yeast_strains": models.YeastStrain,
}

#: Proprietary hop varieties a starter library must not carry (brief: users
#: add those themselves), and vendor names that would mean a copied catalogue.
PROPRIETARY_OR_VENDOR = re.compile(
    r"citra|mosaic|simcoe|amarillo|el dorado|galaxy|nelson|sabro|idaho 7|strata|"
    r"carapils|carafa|caramunich|carahell|weyermann|briess|simpsons|dingemans|"
    r"fermentis|safale|saflager|lallemand|wyeast|white labs|wlp\d|"
    r"whirlfloc|maris otter",
    re.IGNORECASE,
)

NOW = datetime(2026, 6, 15, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def migration():
    spec = importlib.util.spec_from_file_location(
        "hoppybrew_migration_0095_starter_library", MIGRATION_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _migrate(migration, db_session, direction="upgrade"):
    context = MigrationContext.configure(db_session.connection())
    with Operations.context(context):
        getattr(migration, direction)()
    db_session.commit()


def _counts(db_session):
    db_session.expire_all()
    return {key: db_session.query(model).count() for key, model in LIBRARY_MODELS.items()}


def _names(db_session):
    return {
        key: sorted(row.name for row in db_session.query(model).all())
        for key, model in LIBRARY_MODELS.items()
    }


def _run_lifespan():
    async def _go():
        async with main.lifespan(FastAPI()):
            pass

    asyncio.run(_go())


# ---------------------------------------------------------------------------
# the data
# ---------------------------------------------------------------------------


def test_the_data_module_says_it_may_be_reused_and_names_nothing_proprietary():
    header = data.__doc__ or ""
    assert "written for HoppyBrew" in header
    assert "may be reused freely" in header

    for entries in (data.FERMENTABLES, data.HOPS, data.YEASTS, data.MISCS):
        for entry in entries:
            text = " ".join(
                str(value) for value in entry.values() if isinstance(value, (str, list))
            )
            assert not PROPRIETARY_OR_VENDOR.search(text), entry["name"]
            assert "®" not in text and "™" not in text, entry["name"]
    # Generic yeast types: no lab, no product code.
    assert all("laboratory" not in y and "product_id" not in y for y in data.YEASTS)


def test_names_are_unique_within_each_kind():
    for entries in (data.FERMENTABLES, data.HOPS, data.YEASTS, data.MISCS):
        names = [entry["name"].lower() for entry in entries]
        assert len(names) == len(set(names))


def test_fermentable_colours_are_stored_on_the_scales_the_columns_name():
    """EBC in the EBC columns, EBC / 1.97 in the SRM columns (#557, #558)."""
    rows = {row["name"]: row for row in starter_library.fermentable_rows()}
    for row in rows.values():
        assert row["color_ebc_min"] <= row["color_ebc_max"]
        for bound in ("min", "max"):
            ebc, srm = row[f"color_ebc_{bound}"], row[f"color_srm_{bound}"]
            assert srm == pytest.approx(ebc / EBC_PER_SRM, abs=0.005)

    pils = rows["Pilsner malt"]
    assert (pils["color_ebc_min"], pils["color_ebc_max"]) == (3.0, 4.0)
    assert pils["color_srm_max"] == 2.03
    # The crystal grades are named in Lovibond and stored as the EBC they are.
    c60 = rows["Crystal malt 60L (160 EBC)"]
    assert c60["color_ebc_min"] == 160.0
    assert c60["color_lovibond"] == pytest.approx(60, abs=1)
    assert rows["Table sugar (sucrose)"]["color_lovibond"] == 0.0


def test_fermentable_potential_follows_the_yield():
    rows = {row["name"]: row for row in starter_library.fermentable_rows()}
    assert rows["Table sugar (sucrose)"]["potential"] == 1.046
    assert rows["Pale ale malt"]["potential"] == 1.037
    assert rows["Dry malt extract, light"]["recommend_mash"] is False
    assert rows["Pilsner malt"]["recommend_mash"] is True
    for row in rows.values():
        if row["type"] == "Juice" or row["category"] == "sweetener":
            continue
        assert 1.0 < row["potential"] <= 1.046
        assert 0 < row["yield_percent"] <= 100


def test_a_juice_states_its_own_gravity_and_a_sweetener_states_no_strength():
    """The cider entries: what ``modules/must.py`` reads from each."""
    rows = {row["name"]: row for row in starter_library.fermentable_rows()}
    juices = [row for row in rows.values() if row["type"] == "Juice"]
    assert {row["name"] for row in juices} == {
        "Apple juice (shop-bought, clear)", "Apple juice (fresh pressed)", "Pear juice",
    }
    for row in juices:
        # A juice's potential is its specific gravity, and it has no yield.
        assert 1.040 <= row["potential"] <= 1.060
        assert row["yield_percent"] is None
    assert rows["Apple juice (shop-bought, clear)"]["potential"] == 1.047

    # Weighed like sugar: the yield is the share of it that is sugar.
    assert rows["Apple juice concentrate (70 Brix)"]["yield_percent"] == 70.0
    assert rows["Honey"]["yield_percent"] == 76.0

    sweeteners = [row for row in rows.values() if row["category"] == "sweetener"]
    assert {row["name"] for row in sweeteners} == {"Erythritol", "Xylitol", "Stevia"}
    for row in sweeteners:
        assert row["yield_percent"] is None and row["potential"] is None


def test_the_cider_additives_are_in_the_library_with_a_use_a_cider_has():
    rows = {row["name"]: row for row in starter_library.misc_rows()}
    for name, use in {
        "Campden (potassium metabisulphite, E224)": "Must",
        "Potassium sorbate (E202)": "Stabilise",
        "Pectic enzyme": "Must",
        "Yeast nutrient (for juice)": "Must",
        "Acid blend": "Must",
        "Wine tannin": "Must",
    }.items():
        assert rows[name]["use"] == use, name
    # The entry a beer brewer already has is as it was.
    assert "Campden tablet" in rows


def test_hop_and_yeast_ranges_are_ordered():
    for row in starter_library.hop_rows():
        assert row["alpha_acid_min"] <= row["alpha_acid_typical"] <= row["alpha_acid_max"]
        assert row["beta_acid_min"] <= row["beta_acid_max"]
    for row in starter_library.yeast_rows():
        assert row["attenuation_min"] <= row["attenuation_typical"] <= row["attenuation_max"]
        assert row["temp_min"] <= row["temp_optimal_min"] <= row["temp_optimal_max"] <= row["temp_max"]


# ---------------------------------------------------------------------------
# seeding
# ---------------------------------------------------------------------------


def test_the_migration_seeds_an_empty_database(migration, db_session):
    _migrate(migration, db_session)

    assert _counts(db_session) == EXPECTED
    names = _names(db_session)
    assert "Pilsner malt" in names["fermentables"]
    assert "Saaz" in names["hops"]
    assert "Clean American ale" in names["yeasts"]
    assert names["yeasts"] == names["yeast_strains"]
    assert "Campden tablet" in names["miscs"]


def test_the_seeded_rows_read_back_through_the_api(migration, db_session, client):
    """Every read schema accepts them (no NULL where it wants a value)."""
    _migrate(migration, db_session)

    for path, key in (
        ("/library/fermentables?limit=100", "fermentables"),
        ("/library/hops?limit=100", "hops"),
        ("/library/yeasts?limit=100", "yeasts"),
        ("/library/miscs?limit=100", "miscs"),
        ("/yeast-strains?limit=100", "yeast_strains"),
    ):
        response = client.get(path)
        assert response.status_code == 200, (path, response.text[:300])
        assert len(response.json()) == EXPECTED[key], path

    saaz = next(h for h in client.get("/library/hops?limit=100").json() if h["name"] == "Saaz")
    assert (saaz["alpha_acid_min"], saaz["alpha_acid_max"]) == (2.5, 4.5)
    assert saaz["is_active"] is True and saaz["price_currency"] == "EUR"


def test_starter_entries_are_editable_and_deletable_like_any_other(
    migration, db_session, client
):
    _migrate(migration, db_session)
    hops = client.get("/library/hops?limit=100").json()
    cascade = next(h for h in hops if h["name"] == "Cascade")

    response = client.put(f"/library/hops/{cascade['id']}", json={"alpha_acid_typical": 7.2})
    assert response.status_code == 200, response.text
    assert response.json()["alpha_acid_typical"] == 7.2

    # The default delete retires it (``is_active`` false), as for any entry;
    # ``hard_delete`` removes the row.
    assert client.delete(f"/library/hops/{cascade['id']}").status_code == 204
    assert client.get(f"/library/hops/{cascade['id']}").json()["is_active"] is False
    listed = {h["name"] for h in client.get("/library/hops?limit=100").json()}
    assert "Cascade" not in listed
    assert client.delete(f"/library/hops/{cascade['id']}?hard_delete=true").status_code == 204
    assert client.get(f"/library/hops/{cascade['id']}").status_code == 404


@pytest.mark.parametrize(
    "existing",
    ["library hop", "yeast strain", "user", "recipe"],
)
def test_a_database_in_use_gets_nothing(migration, db_session, existing):
    if existing == "library hop":
        db_session.add(models.LibraryHop(name="My own hop"))
    elif existing == "yeast strain":
        db_session.add(models.YeastStrain(name="My house strain"))
    elif existing == "user":
        db_session.add(
            Users(
                username="brewer",
                email="brewer@example.com",
                hashed_password="x",
                role=UserRole.brewer,
            )
        )
    else:
        db_session.add(models.Recipes(name="My recipe"))
    db_session.commit()
    before = _counts(db_session)

    _migrate(migration, db_session)

    assert _counts(db_session) == before


def test_a_deleted_entry_does_not_come_back(migration, db_session, client):
    """Nothing at startup re-seeds: what the brewer deletes stays deleted."""
    _migrate(migration, db_session)
    for path in ("/library/fermentables", "/library/hops", "/library/yeasts", "/library/miscs"):
        for row in client.get(f"{path}?limit=100").json():
            assert client.delete(f"{path}/{row['id']}?hard_delete=true").status_code == 204
    for row in client.get("/yeast-strains?limit=100").json():
        assert client.delete(f"/yeast-strains/{row['id']}").status_code == 204
    assert _counts(db_session) == {key: 0 for key in EXPECTED}

    # A restart: the whole startup sequence, then the seeder's own guard on a
    # database that has a user now (as every used install has).
    _run_lifespan()
    db_session.add(
        Users(username="brewer", email="brewer@example.com", hashed_password="x", role=UserRole.brewer)
    )
    db_session.commit()
    assert starter_library.seed_fresh_database(db_session.connection()) == {
        key: 0 for key in EXPECTED
    }
    db_session.commit()

    assert _counts(db_session) == {key: 0 for key in EXPECTED}


def test_one_deleted_entry_stays_deleted_across_a_restart(migration, db_session, client):
    _migrate(migration, db_session)
    lactose = next(
        f for f in client.get("/library/fermentables?limit=100").json() if f["name"] == "Lactose"
    )
    assert client.delete(f"/library/fermentables/{lactose['id']}").status_code == 204

    _run_lifespan()

    # Retired stays retired: not back in the list, not re-added beside it.
    listed = [f["name"] for f in client.get("/library/fermentables?limit=100").json()]
    assert "Lactose" not in listed
    assert len(listed) == EXPECTED["fermentables"] - 1
    assert _names(db_session)["fermentables"].count("Lactose") == 1


def test_the_downgrade_leaves_the_rows(migration, db_session):
    _migrate(migration, db_session)
    _migrate(migration, db_session, "downgrade")
    assert _counts(db_session) == EXPECTED


# ---------------------------------------------------------------------------
# with the demo data
# ---------------------------------------------------------------------------


def test_the_demo_seeds_on_top_and_removes_cleanly(migration, db_session):
    _migrate(migration, db_session)
    starter = _names(db_session)

    made = demo.seed_demo(db_session, now=NOW, announce=lambda _text: None)
    assert made["recipes"] == 11

    # No duplicate names in any library table, and the starter set unchanged.
    after_demo = _names(db_session)
    for key, names in after_demo.items():
        assert len(names) == len({n.lower() for n in names}), key
    assert after_demo == starter

    removed = demo.remove_demo(db_session)
    assert removed["recipes"] == 11
    assert _names(db_session) == starter
    assert _counts(db_session) == EXPECTED


def test_the_demo_first_boot_still_seeds_after_the_starter_library(
    migration, db_session, monkeypatch, capsys
):
    """The starter library has no recipes, so HOPPYBREW_DEMO_DATA still fires."""
    _migrate(migration, db_session)
    monkeypatch.setenv(demo.DEMO_FLAG_ENV, "true")

    made = demo.seed_on_first_boot(db_session)

    assert made is not None and made["recipes"] == 11
    assert seeds_main(["demo", "--remove"], session_factory=lambda: db_session) == 0
    assert "removed" in capsys.readouterr().out
    assert _counts(db_session) == EXPECTED


# ---------------------------------------------------------------------------
# python -m seeds starter_library (an existing install, opt-in)
# ---------------------------------------------------------------------------


def test_the_opt_in_seed_adds_only_what_is_missing(db_session, capsys):
    db_session.add(models.LibraryHop(name="cascade", alpha_acid_typical=7.0))
    db_session.add(models.LibraryHop(name="My own hop"))
    db_session.commit()

    assert seeds_main(["starter_library"], session_factory=lambda: db_session) == 0
    assert "starter_library:" in capsys.readouterr().out

    hops = _names(db_session)["hops"]
    # The brewer's own "cascade" is kept as it was, not doubled.
    assert [h for h in hops if h.lower() == "cascade"] == ["cascade"]
    assert "My own hop" in hops
    assert len(hops) == EXPECTED["hops"] + 1
    assert _counts(db_session)["fermentables"] == EXPECTED["fermentables"]

    # A second run adds nothing.
    assert starter_library.add_missing(db_session) == {key: 0 for key in EXPECTED}
