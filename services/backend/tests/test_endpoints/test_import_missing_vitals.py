"""An import leaves a vital the source did not carry NULL, never 0 (GitHub #421).

#421 found six recipes on the self-hosted install that read ``0`` EBC, ``0.0%``
ABV and ``0`` IBU, with ``og`` and ``fg`` of exactly 1, and asked that the
importer stop inventing zeros for a value the source did not have.

Both importers were checked for that when the issue was worked on, and neither
does: an absent key, a ``null`` and an empty string all come out NULL from the
Brewfather importer, and an absent or empty element comes out NULL from the
BeerXML one. The tests below pin that, which is the first acceptance point of
the issue.

What the importers do store is a zero **the source itself states**. The six
rows also hold an efficiency of 75, a batch size of 50 and a primary
temperature of 20, and the importer has no defaults of its own to put there
(pinned below as well), so those figures -- and by the same route the zeros and
the gravities of 1 -- were written out in the file that was imported. That file
was not available when this was written; the likely reading is a recipe that
had no ingredients yet, for which the exporting program computes 0% and 1.000.

Whether a stated 0 should be read as "nothing" is a decision about the data,
not a bug in the parsing, so it is recorded here as the behaviour of today and
not changed: an IBU of 0 is also the true figure for a recipe without hops.
"""

import io
import json

import pytest

import Database.Models as models

VITALS = ("og", "fg", "est_og", "est_fg", "abv", "est_abv", "ibu", "est_color")


def _brewfather_export(recipe):
    return {
        "_type": "Brewfather_Export_User_1",
        "data": {
            "inventory": {"fermentables": [], "hops": [], "yeasts": [], "miscs": []},
            "profiles": {},
            "recipes": [recipe],
            "batches": [],
        },
    }


def _import_brewfather(client, recipe):
    payload = json.dumps(_brewfather_export(recipe)).encode("utf-8")
    files = {"file": ("export.json", io.BytesIO(payload), "application/json")}
    response = client.post("/imports/brewfather", files=files)
    assert response.status_code == 200, response.text
    assert response.json()["stats"]["recipes"] == 1


def _only_recipe(db_session):
    return db_session.query(models.Recipes).filter_by(is_batch=False).one()


BREWFATHER_KEYS = ("og", "fg", "fgEstimated", "abv", "ibu", "color")


@pytest.mark.parametrize(
    "missing",
    [
        pytest.param({}, id="keys absent"),
        pytest.param({key: None for key in BREWFATHER_KEYS}, id="keys null"),
        pytest.param({key: "" for key in BREWFATHER_KEYS}, id="keys empty"),
    ],
)
def test_brewfather_import_leaves_vitals_the_source_omits_null(
    client, db_session, missing
):
    _import_brewfather(
        client,
        {
            "_id": "recipe-1",
            "name": "Not designed yet",
            "type": "All Grain",
            "batchSize": 20,
            # A water block, as on the six rows in the issue: only the import
            # path creates one, so this is the path they came through.
            "water": {"source": {"name": "Tap", "calcium": 40}},
            **missing,
        },
    )

    recipe = _only_recipe(db_session)
    assert recipe.name == "Not designed yet"
    assert recipe.batch_size == 20
    assert len(recipe.water_profiles) == 1
    stored = {column: getattr(recipe, column) for column in VITALS}
    assert stored == {column: None for column in VITALS}
    # Nor a default the source did not state.
    assert recipe.efficiency is None
    assert recipe.primary_temp is None


def test_brewfather_import_stores_a_zero_the_source_states(client, db_session):
    """Today's behaviour, recorded: see the module docstring.

    This is what an ingredient-less Brewfather recipe exports, and what the six
    rows in #421 hold.
    """
    _import_brewfather(
        client,
        {
            "_id": "recipe-1",
            "name": "Empty draft",
            "batchSize": 50,
            "efficiency": 75,
            "primaryTemp": 20,
            "og": 1,
            "fg": 1,
            "abv": 0,
            "ibu": 0,
            "color": 0,
        },
    )

    recipe = _only_recipe(db_session)
    assert (recipe.og, recipe.fg) == (1, 1)
    assert (recipe.abv, recipe.est_abv, recipe.ibu, recipe.est_color) == (0, 0, 0, 0)
    assert (recipe.efficiency, recipe.batch_size, recipe.primary_temp) == (75, 50, 20)


BEERXML_WITHOUT_VITALS = b"""<?xml version="1.0" encoding="utf-8"?>
<RECIPES>
<RECIPE>
 <NAME>No vitals</NAME>
 <VERSION>1</VERSION>
 <TYPE>All Grain</TYPE>
 <BREWER>Test Brewer</BREWER>
 <BATCH_SIZE>20.0</BATCH_SIZE>
 <BOIL_SIZE>25.0</BOIL_SIZE>
 <BOIL_TIME>60</BOIL_TIME>
 %s
</RECIPE>
</RECIPES>
"""

EMPTY_ELEMENTS = b"""<OG></OG><FG></FG><EST_OG></EST_OG><EST_FG></EST_FG>
 <ABV></ABV><EST_ABV></EST_ABV><IBU/><EST_COLOR/><EFFICIENCY></EFFICIENCY>"""


@pytest.mark.parametrize(
    "elements",
    [
        pytest.param(b"", id="elements absent"),
        pytest.param(EMPTY_ELEMENTS, id="elements empty"),
    ],
)
def test_beerxml_import_leaves_vitals_the_source_omits_null(
    client, db_session, elements
):
    xml = BEERXML_WITHOUT_VITALS % elements
    files = {"file": ("recipe.xml", io.BytesIO(xml), "application/xml")}

    response = client.post("/recipes/import/beerxml", files=files)

    assert response.status_code == 200, response.text
    assert response.json()["imported_count"] == 1, response.text
    recipe = _only_recipe(db_session)
    assert recipe.name == "No vitals"
    stored = {column: getattr(recipe, column) for column in VITALS}
    assert stored == {column: None for column in VITALS}
    assert recipe.efficiency is None

    # And the API hands the page a null, which it renders as a dash.
    shown = client.get(f"/recipes/{recipe.id}").json()
    assert [shown[column] for column in ("abv", "ibu", "est_color")] == [None] * 3
