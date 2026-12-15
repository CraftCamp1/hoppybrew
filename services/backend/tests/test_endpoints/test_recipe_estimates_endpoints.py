"""A recipe built in the app gets an estimated OG, FG and ABV, and so an IBU.

The recipe page adds ingredients one at a time; each malt or yeast change
re-estimates ``est_og``, ``est_fg`` and ``est_abv`` (``modules.recipe_estimates``)
and each hop change works the IBU out at the recipe's ``og`` or, without one,
at the estimate. A change to the batch size, efficiency, OG or FG through the
edit form does the same. ``og``, ``fg`` and ``abv`` -- typed or imported -- are
never written, and an imported recipe reads exactly as it did.
"""

import io
import json

import pytest

import Database.Models as models
from modules.brewing_calculations import recipe_ibu
from modules.colour import grist_colour_srm

# 5 kg at 37 ppg in 20 L at 75 %: 57.9 points (see test_recipe_estimates).
PALE = {"name": "Pale malt", "type": "Grain", "amount": 5.0, "potential": 1.037, "color": 2.0}
MAGNUM = {"name": "Magnum", "amount": 25.0, "alpha": 12.0, "use": "Boil", "time": 60, "form": "Pellet"}
VITALS = ("og", "fg", "abv", "ibu", "est_og", "est_fg", "est_abv", "est_color")


def _create(client, name, **fields):
    body = {
        "name": name,
        "type": "All Grain",
        "batch_size": 20.0,
        "boil_time": 60,
        "efficiency": 75.0,
        "hops": [],
        "fermentables": [],
        "yeasts": [],
        "miscs": [],
    }
    body.update(fields)
    response = client.post("/recipes", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def _get(client, recipe_id):
    response = client.get(f"/recipes/{recipe_id}")
    assert response.status_code == 200, response.text
    return response.json()


def _add(client, recipe_id, segment, row):
    response = client.post(f"/recipes/{recipe_id}/ingredients/{segment}", json=row)
    assert response.status_code == 201, response.text
    return response.json()


def test_a_recipe_built_from_scratch_gets_og_fg_abv_and_then_an_ibu(client):
    recipe = _create(client, "From scratch")
    rid = recipe["id"]
    assert recipe["og"] is None and recipe["est_og"] is None

    # A hop before any malt: no gravity, so no IBU yet.
    hop = _add(client, rid, "hops", MAGNUM)
    assert _get(client, rid)["ibu"] is None

    _add(client, rid, "fermentables", PALE)
    after = _get(client, rid)
    assert after["est_og"] == pytest.approx(1.0579, abs=1e-4)
    assert after["est_fg"] == pytest.approx(1.0145, abs=1e-4)  # typical 75 %
    assert after["est_abv"] == pytest.approx(5.70, abs=0.02)
    # The brewer's own figures stay empty: these are estimates.
    assert (after["og"], after["fg"], after["abv"]) == (None, None, None)
    # The malt moved the gravity the IBU is worked out at: the hop has one now.
    assert after["ibu"] == pytest.approx(
        recipe_ibu([MAGNUM], after["est_og"], 20.0, boil_time_min=60)
    )
    assert 25 < after["ibu"] < 60

    # A yeast's attenuation moves the FG and ABV, not the OG or the IBU.
    _add(client, rid, "yeasts", {"name": "US-05", "attenuation": 81.0})
    yeasted = _get(client, rid)
    assert yeasted["est_og"] == after["est_og"]
    assert yeasted["est_fg"] == pytest.approx(1 + 0.0579 * 0.19, abs=1e-4)
    assert yeasted["est_abv"] > after["est_abv"]
    assert yeasted["ibu"] == pytest.approx(after["ibu"])

    # Doubling the hop doubles the IBU, at the estimate.
    doubled = dict(MAGNUM, amount=50.0)
    assert client.put(
        f"/recipes/{rid}/ingredients/hops/{hop['id']}", json=doubled
    ).status_code == 200
    assert _get(client, rid)["ibu"] == pytest.approx(2 * after["ibu"])


def test_removing_the_last_malt_clears_the_estimates_and_the_ibu_they_gave(client):
    rid = _create(client, "Emptied")["id"]
    malt = _add(client, rid, "fermentables", PALE)
    _add(client, rid, "hops", MAGNUM)
    assert _get(client, rid)["ibu"] is not None

    assert client.delete(f"/recipes/{rid}/ingredients/fermentables/{malt['id']}").status_code == 204
    after = _get(client, rid)
    assert [after[k] for k in ("est_og", "est_fg", "est_abv", "ibu")] == [None] * 4


def test_a_malt_without_a_yield_or_potential_gives_no_estimate(client):
    rid = _create(client, "Unknown malt")["id"]
    _add(client, rid, "fermentables", {"name": "Mystery", "type": "Grain", "amount": 4.0})
    assert _get(client, rid)["est_og"] is None


def test_the_edit_forms_batch_size_and_efficiency_re_estimate(client):
    rid = _create(client, "Resized")["id"]
    _add(client, rid, "fermentables", PALE)
    _add(client, rid, "hops", MAGNUM)
    first = _get(client, rid)

    assert client.patch(f"/recipes/{rid}", json={"efficiency": 65.0}).status_code == 200
    at_65 = _get(client, rid)
    assert (at_65["est_og"] - 1) == pytest.approx((first["est_og"] - 1) * 65 / 75, abs=1e-4)
    assert at_65["ibu"] != first["ibu"]  # a lower gravity bitters more

    assert client.patch(f"/recipes/{rid}", json={"batch_size": 25.0}).status_code == 200
    at_25 = _get(client, rid)
    assert (at_25["est_og"] - 1) == pytest.approx((at_65["est_og"] - 1) * 20 / 25, abs=1e-4)
    assert at_25["est_color"] == pytest.approx(grist_colour_srm([(5.0, 2.0)], 25.0))
    assert at_25["ibu"] == pytest.approx(
        recipe_ibu([MAGNUM], at_25["est_og"], 25.0, boil_time_min=60)
    )


def test_no_efficiency_anywhere_falls_back_to_75_and_the_equipment_wins_over_it(client, db_session):
    rid = _create(client, "No efficiency", efficiency=None)["id"]
    _add(client, rid, "fermentables", PALE)
    assert _get(client, rid)["est_og"] == pytest.approx(1.0579, abs=1e-4)

    pot = models.EquipmentProfiles(name="Pot 30", brewhouse_efficiency=60.0)
    db_session.add(pot)
    db_session.commit()
    assert client.patch(f"/recipes/{rid}", json={"equipment_id": pot.id}).status_code == 200
    assert _get(client, rid)["est_og"] == pytest.approx(1 + 0.0579 * 60 / 75, abs=1e-4)


def test_a_typed_og_and_fg_are_kept_and_drive_the_fg_abv_and_ibu(client):
    rid = _create(client, "Typed OG")["id"]
    _add(client, rid, "fermentables", PALE)
    _add(client, rid, "hops", MAGNUM)

    response = client.patch(f"/recipes/{rid}", json={"og": 1.050})
    assert response.status_code == 200, response.text
    typed = _get(client, rid)
    assert typed["og"] == 1.050
    assert typed["est_og"] == pytest.approx(1.0579, abs=1e-4)  # still the bill's
    assert typed["est_fg"] == pytest.approx(1.0125, abs=1e-4)  # from the typed OG
    assert typed["ibu"] == pytest.approx(recipe_ibu([MAGNUM], 1.050, 20.0, boil_time_min=60))

    assert client.patch(f"/recipes/{rid}", json={"fg": 1.010}).status_code == 200
    both = _get(client, rid)
    assert both["fg"] == 1.010
    assert both["est_abv"] == pytest.approx(0.040 * 131.25, abs=0.01)

    # Adding a malt re-estimates, and never writes over the typed gravities.
    _add(client, rid, "fermentables", dict(PALE, name="Munich", amount=1.0))
    more = _get(client, rid)
    assert (more["og"], more["fg"]) == (1.050, 1.010)
    assert more["est_og"] > typed["est_og"]
    assert more["ibu"] == pytest.approx(typed["ibu"])  # still at the typed OG

    # Emptying the OG box unsets it: the estimate takes over again.
    assert client.patch(f"/recipes/{rid}", json={"og": None}).status_code == 200
    cleared = _get(client, rid)
    assert cleared["og"] is None
    assert cleared["ibu"] == pytest.approx(
        recipe_ibu([MAGNUM], cleared["est_og"], 20.0, boil_time_min=60)
    )


@pytest.mark.parametrize("field", ["og", "fg"])
def test_a_zero_gravity_is_refused_so_empty_must_mean_unset(client, field):
    rid = _create(client, f"Zero {field}")["id"]
    assert client.patch(f"/recipes/{rid}", json={field: 0}).status_code == 422


def test_a_form_that_sends_values_back_unchanged_touches_no_figure(client):
    rid = _create(client, "Unchanged", og=1.048, ibu=40.0, est_og=1.047, est_abv=4.9)["id"]
    before = _get(client, rid)
    body = {"batch_size": 20.0, "efficiency": 75.0, "og": 1.048, "fg": None, "notes": "x"}
    assert client.patch(f"/recipes/{rid}", json=body).status_code == 200
    after = _get(client, rid)
    assert {k: after[k] for k in VITALS} == {k: before[k] for k in VITALS}


# ---------------------------------------------------------------------------
# Imported recipes read exactly as before
# ---------------------------------------------------------------------------

BREWFATHER_RECIPE = {
    "_id": "bf-1",
    "name": "Imported pale ale",
    "type": "All Grain",
    "batchSize": 23,
    "boilTime": 60,
    "efficiency": 72,
    "og": 1.052,
    "fg": 1.011,
    "fgEstimated": 1.011,
    "abv": 5.4,
    "ibu": 38.6,
    "color": 6.1,
    "fermentables": [
        {"name": "Pale Ale Malt", "type": "Grain", "amount": 5.2, "potential": 1.037,
         "potentialPercentage": 80.4, "color": 3.0},
    ],
    "hops": [
        {"name": "Magnum", "amount": 20, "alpha": 12.5, "use": "Boil", "time": 60, "type": "Pellet"},
    ],
    "yeasts": [{"name": "US-05", "attenuation": 81, "amount": 1}],
}


def _import_brewfather(client, recipe):
    export = {
        "_type": "Brewfather_Export_User_1",
        "data": {
            "inventory": {"fermentables": [], "hops": [], "yeasts": [], "miscs": []},
            "profiles": {},
            "recipes": [recipe],
            "batches": [],
        },
    }
    files = {"file": ("export.json", io.BytesIO(json.dumps(export).encode()), "application/json")}
    response = client.post("/imports/brewfather", files=files)
    assert response.status_code == 200, response.text


BEERXML = b"""<?xml version="1.0" encoding="utf-8"?>
<RECIPES><RECIPE>
 <NAME>Imported bitter</NAME><VERSION>1</VERSION><TYPE>All Grain</TYPE>
 <BREWER>Someone</BREWER><BATCH_SIZE>20.0</BATCH_SIZE><BOIL_SIZE>25.0</BOIL_SIZE>
 <BOIL_TIME>60</BOIL_TIME><EFFICIENCY>70</EFFICIENCY>
 <OG>1.044</OG><FG>1.010</FG><EST_OG>1.045</EST_OG><EST_FG>1.011</EST_FG>
 <IBU>31.0</IBU><EST_ABV>4.4</EST_ABV><EST_COLOR>9.0</EST_COLOR>
 <FERMENTABLES><FERMENTABLE><NAME>Maris Otter</NAME><VERSION>1</VERSION>
  <TYPE>Grain</TYPE><AMOUNT>4.0</AMOUNT><YIELD>81</YIELD><COLOR>3</COLOR>
 </FERMENTABLE></FERMENTABLES>
 <HOPS><HOP><NAME>Fuggle</NAME><VERSION>1</VERSION><ALPHA>4.5</ALPHA>
  <AMOUNT>0.04</AMOUNT><USE>Boil</USE><TIME>60</TIME></HOP></HOPS>
 <YEASTS><YEAST><NAME>S-04</NAME><VERSION>1</VERSION><TYPE>Ale</TYPE><FORM>Dry</FORM>
  <AMOUNT>0.011</AMOUNT><ATTENUATION>75</ATTENUATION></YEAST></YEASTS>
</RECIPE></RECIPES>
"""


def _import_beerxml(client):
    files = {"file": ("recipe.xml", io.BytesIO(BEERXML), "application/xml")}
    response = client.post("/recipes/import/beerxml", files=files)
    assert response.status_code == 200, response.text
    assert response.json()["imported_count"] == 1, response.text


def _only(db_session, name):
    return db_session.query(models.Recipes).filter_by(name=name, is_batch=False).one()


@pytest.mark.parametrize(
    "importer, name, stated",
    [
        pytest.param(
            lambda client: _import_brewfather(client, BREWFATHER_RECIPE),
            "Imported pale ale",
            {"og": 1.052, "fg": 1.011, "abv": 5.4, "ibu": 38.6,
             "est_og": 1.052, "est_fg": 1.011, "est_abv": 5.4, "est_color": 6.1},
            id="brewfather",
        ),
        pytest.param(
            _import_beerxml,
            "Imported bitter",
            {"og": 1.044, "fg": 1.010, "abv": None, "ibu": 31.0,
             "est_og": 1.045, "est_fg": 1.011, "est_abv": 4.4, "est_color": 9.0},
            id="beerxml",
        ),
    ],
)
def test_an_imported_recipe_displays_as_before_and_keeps_its_gravities(
    client, db_session, importer, name, stated
):
    importer(client)
    rid = _only(db_session, name).id

    shown = _get(client, rid)
    assert {k: shown[k] for k in stated} == pytest.approx(stated)

    # A malt added in the app re-estimates est_*, never the imported og/fg/abv,
    # and the IBU stays at the imported OG's figure (a malt does not move it).
    _add(client, rid, "fermentables", {"name": "Crystal", "type": "Grain", "amount": 0.3,
                                       "potential": 1.034, "color": 60.0})
    after = _get(client, rid)
    kept = {key: stated[key] for key in ("og", "fg", "abv", "ibu")}
    assert {key: after[key] for key in kept} == pytest.approx(kept)
    assert after["est_og"] != stated["est_og"]

    # The edit form sends the stated gravities back unchanged: nothing moves.
    body = {"og": after["og"], "fg": after["fg"], "batch_size": after["batch_size"],
            "efficiency": after["efficiency"]}
    assert client.patch(f"/recipes/{rid}", json=body).status_code == 200
    again = _get(client, rid)
    assert {k: again[k] for k in VITALS} == {k: after[k] for k in VITALS}
