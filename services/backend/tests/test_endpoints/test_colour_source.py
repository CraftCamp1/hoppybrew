"""Every writer of a colour says who wrote it (#558, ``0092_colour_source``).

``recipe_fermentables.color_source``, ``inventory_fermentables.color_source``
and ``recipes.est_color_source`` are the server's: NULL is "written before
0092", and ``tools.repair_colour_scale`` looks only at NULL rows. So:

* each importer writes the right scale *and* its own marker;
* a value typed into the app or sent to the API is ``entered``;
* a copy (clone, batch snapshot, batch rows) carries the marker with the value;
* an edit that leaves a colour as it was keeps its marker -- above all a NULL
  one, or a pre-#557 Lovibond would pass for a checked SRM because its recipe
  was saved;
* the app's own Morey figure is ``computed``.
"""

import io
import json
from pathlib import Path

import pytest

import Database.Models as models
from modules import colour

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
BEERXML = FIXTURES / "beerxml_required_only.xml"
BREWFATHER = FIXTURES / "brewfather_export_reimport.json"

CRYSTAL = (
    b"</FERMENTABLE>\n"
    b"      <FERMENTABLE><NAME>Crystal 60</NAME><VERSION>1</VERSION><TYPE>Grain</TYPE>"
    b"<AMOUNT>0.3</AMOUNT><YIELD>72.0</YIELD><COLOR>60.0</COLOR></FERMENTABLE>\n"
    b"    </FERMENTABLES>"
)


def _body(name, **fields):
    return {
        "name": name,
        "version": 1,
        "type": "All Grain",
        "batch_size": 20.0,
        "hops": [],
        "fermentables": [],
        "yeasts": [],
        "miscs": [],
        **fields,
    }


def _fermentables(db, recipe_id):
    db.expire_all()
    return {
        row.name: row
        for row in db.query(models.RecipeFermentable).filter_by(recipe_id=recipe_id)
    }


def _recipe(db, recipe_id):
    db.expire_all()
    return db.get(models.Recipes, recipe_id)


# --------------------------------------------------------------------------
# importers
# --------------------------------------------------------------------------


def test_beerxml_import_writes_srm_and_says_beerxml(client, db_session):
    xml = BEERXML.read_bytes().replace(b"</FERMENTABLE>\n    </FERMENTABLES>", CRYSTAL)
    xml = xml.replace(b"</RECIPE>", b"<EST_COLOR>12.5</EST_COLOR></RECIPE>", 1)
    response = client.post(
        "/recipes/import/beerxml",
        files={"file": ("c.xml", io.BytesIO(xml), "application/xml")},
    )
    assert response.status_code == 200, response.text
    recipe_id = response.json()["recipe_ids"][0]

    rows = _fermentables(db_session, recipe_id)
    assert rows["Crystal 60"].color == pytest.approx(colour.lovibond_to_srm(60))
    assert {row.color_source for row in rows.values()} == {"beerxml"}
    recipe = _recipe(db_session, recipe_id)
    assert recipe.est_color == 12.5  # EST_COLOR is SRM: stored as it comes
    assert recipe.est_color_source == "beerxml"


def test_brewfather_import_says_brewfather_down_to_the_batch_rows(client, db_session):
    export = json.loads(BREWFATHER.read_text())
    response = client.post(
        "/imports/brewfather",
        files={
            "file": (
                "bf.json", io.BytesIO(json.dumps(export).encode()), "application/json"
            )
        },
    )
    assert response.status_code == 200, response.text

    db_session.expire_all()
    malts = db_session.query(models.RecipeFermentable).all()
    assert malts, "the fixture has malts"
    for row in malts:
        assert row.color_source == ("brewfather" if row.color is not None else None)
    for recipe in db_session.query(models.Recipes).all():
        expected = "brewfather" if recipe.est_color is not None else None
        assert recipe.est_color_source == expected, recipe.name
    batch_malts = db_session.query(models.InventoryFermentable).all()
    for row in batch_malts:
        assert row.color_source == ("brewfather" if row.color is not None else None)


def test_brewfather_recipe_colours_keep_their_decimals(db_session):
    """Item 2 of #558: no ``int()`` on the way in (0089 widened the columns)."""
    from modules.brewfather_importer import _build_recipe_fermentables

    recipe = models.Recipes(name="Pils", batch_size=20.0)
    db_session.add(recipe)
    db_session.flush()
    _build_recipe_fermentables(
        db_session, recipe, [{"name": "Pilsner", "color": 1.6, "amount": 4.0}], {}
    )
    db_session.flush()
    db_session.expire_all()
    row = db_session.query(models.RecipeFermentable).filter_by(recipe_id=recipe.id).one()
    assert (row.color, row.color_source) == (1.6, "brewfather")
    db_session.rollback()


# --------------------------------------------------------------------------
# typed / sent through the API
# --------------------------------------------------------------------------


@pytest.fixture
def entered(client):
    response = client.post(
        "/recipes",
        json=_body(
            "Typed Pale",
            est_color=9.14,
            fermentables=[
                {"name": "Pale malt", "type": "Grain", "amount": 4.0, "color": 1.6},
                {"name": "Sugar", "type": "Sugar", "amount": 0.2},
            ],
        ),
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_a_new_recipe_is_entered(db_session, entered):
    rows = _fermentables(db_session, entered["id"])
    assert rows["Pale malt"].color_source == "entered"
    assert rows["Sugar"].color_source is None  # no colour, no marker
    assert _recipe(db_session, entered["id"]).est_color_source == "entered"


def test_a_recipe_without_a_colour_has_no_marker(client, db_session):
    response = client.post("/recipes", json=_body("No Colour"))
    assert response.status_code == 201, response.text
    assert _recipe(db_session, response.json()["id"]).est_color_source is None


def _legacy(db_session, recipe_id):
    """Make the recipe look written before 0092: every marker NULL, Lovibond in."""
    for row in db_session.query(models.RecipeFermentable).filter_by(recipe_id=recipe_id):
        row.color_source = None
    db_session.query(models.RecipeFermentable).filter_by(
        recipe_id=recipe_id, name="Pale malt"
    ).update({"color": 60.0})
    db_session.get(models.Recipes, recipe_id).est_color_source = None
    db_session.commit()


def test_a_put_keeps_the_marker_of_every_colour_it_did_not_change(
    client, db_session, entered
):
    _legacy(db_session, entered["id"])
    body = _body(
        "Typed Pale",
        est_color=9.14,
        fermentables=[
            # Unchanged: still the legacy number, still unmarked.
            {"name": "Pale malt", "type": "Grain", "amount": 5.0, "color": 60.0},
            # A new malt, and a colour given to the sugar: entered.
            {"name": "Crystal 40", "type": "Grain", "amount": 0.3, "color": 53.4},
            {"name": "Sugar", "type": "Sugar", "amount": 0.2, "color": 0.5},
        ],
    )
    response = client.put(f"/recipes/{entered['id']}", json=body)
    assert response.status_code == 200, response.text

    rows = _fermentables(db_session, entered["id"])
    assert (rows["Pale malt"].color, rows["Pale malt"].color_source) == (60.0, None)
    assert rows["Crystal 40"].color_source == "entered"
    assert rows["Sugar"].color_source == "entered"
    assert _recipe(db_session, entered["id"]).est_color_source is None


def test_a_put_that_changes_a_colour_marks_it_entered(client, db_session, entered):
    _legacy(db_session, entered["id"])
    body = _body(
        "Typed Pale",
        est_color=10.0,
        fermentables=[
            {"name": "Pale malt", "type": "Grain", "amount": 4.0, "color": 80.52},
        ],
    )
    assert client.put(f"/recipes/{entered['id']}", json=body).status_code == 200
    assert _fermentables(db_session, entered["id"])["Pale malt"].color_source == "entered"
    assert _recipe(db_session, entered["id"]).est_color_source == "entered"


def test_a_patch_marks_est_color_only_when_it_changes(client, db_session, entered):
    _legacy(db_session, entered["id"])
    url = f"/recipes/{entered['id']}"

    assert client.patch(url, json={"notes": "x"}).status_code == 200
    assert _recipe(db_session, entered["id"]).est_color_source is None
    assert client.patch(url, json={"est_color": 9.14}).status_code == 200
    assert _recipe(db_session, entered["id"]).est_color_source is None
    assert client.patch(url, json={"est_color": 11.0}).status_code == 200
    assert _recipe(db_session, entered["id"]).est_color_source == "entered"
    assert client.patch(url, json={"est_color": None}).status_code == 200
    assert _recipe(db_session, entered["id"]).est_color_source is None


def test_the_ingredient_routes_mark_a_new_or_changed_colour(client, db_session, entered):
    _legacy(db_session, entered["id"])
    base = f"/recipes/{entered['id']}/ingredients/fermentables"
    pale = _fermentables(db_session, entered["id"])["Pale malt"]

    # Saved with the same colour (a new amount): the legacy row stays unmarked.
    same = {"name": "Pale malt", "type": "Grain", "amount": 4.5, "color": 60.0}
    assert client.put(f"{base}/{pale.id}", json=same).status_code == 200
    assert _fermentables(db_session, entered["id"])["Pale malt"].color_source is None

    changed = dict(same, color=80.52)
    assert client.put(f"{base}/{pale.id}", json=changed).status_code == 200
    assert _fermentables(db_session, entered["id"])["Pale malt"].color_source == "entered"

    added = client.post(base, json={"name": "Munich", "amount": 1.0, "color": 9.0})
    assert added.status_code in (200, 201), added.text
    assert _fermentables(db_session, entered["id"])["Munich"].color_source == "entered"


def test_a_clone_carries_the_markers(client, db_session, entered):
    _legacy(db_session, entered["id"])
    db_session.query(models.RecipeFermentable).filter_by(
        recipe_id=entered["id"], name="Sugar"
    ).update({"color_source": "beerxml"})
    db_session.commit()

    response = client.post(f"/recipes/{entered['id']}/clone")
    assert response.status_code in (200, 201), response.text
    rows = _fermentables(db_session, response.json()["id"])
    assert rows["Pale malt"].color_source is None
    assert rows["Sugar"].color_source == "beerxml"


def test_the_inventory_fermentable_routes_mark_what_they_write(client, db_session):
    created = client.post(
        "/inventory/fermentables", json={"name": "Loose malt", "color": 3.0}
    )
    assert created.status_code == 201, created.text
    row_id = created.json()["id"]
    db_session.expire_all()
    row = db_session.get(models.InventoryFermentable, row_id)
    assert row.color_source == "entered"

    row.color_source = None  # as if written before 0092
    db_session.commit()
    body = {"name": "Loose malt", "color": 3.0, "amount": 2.0}
    assert client.put(f"/inventory/fermentables/{row_id}", json=body).status_code == 200
    db_session.expire_all()
    assert db_session.get(models.InventoryFermentable, row_id).color_source is None
    body["color"] = 4.0
    assert client.put(f"/inventory/fermentables/{row_id}", json=body).status_code == 200
    db_session.expire_all()
    assert db_session.get(models.InventoryFermentable, row_id).color_source == "entered"


def test_the_marker_is_not_a_field_clients_send(client):
    body = _body("Sneaky", est_color=5.0, est_color_source="beerxml")
    assert client.post("/recipes", json=body).status_code == 422
    body = _body(
        "Sneaky 2",
        fermentables=[{"name": "Pale", "color": 3.0, "color_source": "beerxml"}],
    )
    assert client.post("/recipes", json=body).status_code == 422


# --------------------------------------------------------------------------
# batches
# --------------------------------------------------------------------------


def _create_batch(client, recipe_id):
    response = client.post(
        "/batches",
        json={
            "recipe_id": recipe_id,
            "batch_name": "Colour Batch",
            "batch_number": 1,
            "batch_size": 20.0,
            "brewer": "Tester",
            "brew_date": "2026-12-01",
        },
    )
    assert response.status_code in (200, 201), response.text
    return response.json()


def test_a_batch_carries_the_markers_to_its_snapshot_and_rows(
    client, db_session, entered
):
    _legacy(db_session, entered["id"])
    db_session.query(models.RecipeFermentable).filter_by(
        recipe_id=entered["id"], name="Sugar"
    ).update({"color": 0.5, "color_source": "beerxml"})
    db_session.get(models.Recipes, entered["id"]).est_color_source = "entered"
    db_session.commit()

    batch = _create_batch(client, entered["id"])

    snapshot_rows = _fermentables(db_session, batch["recipe_id"])
    assert snapshot_rows["Pale malt"].color_source is None
    assert snapshot_rows["Sugar"].color_source == "beerxml"
    assert _recipe(db_session, batch["recipe_id"]).est_color_source == "entered"
    batch_rows = {
        row.name: row
        for row in db_session.query(models.InventoryFermentable).filter_by(
            batch_id=batch["id"]
        )
    }
    assert batch_rows["Pale malt"].color_source is None
    assert batch_rows["Sugar"].color_source == "beerxml"


def test_a_colour_recomputed_on_brew_day_is_computed(client, db_session, entered):
    batch = _create_batch(client, entered["id"])
    pale = (
        db_session.query(models.InventoryFermentable)
        .filter_by(batch_id=batch["id"], name="Pale malt")
        .one()
    )
    pale.amount = 6.0
    db_session.commit()

    response = client.put(f"/batches/{batch['id']}/status", json={"status": "brewing"})
    assert response.status_code == 200, response.text
    snapshot = _recipe(db_session, batch["recipe_id"])
    assert snapshot.est_color_source == "computed"
    assert snapshot.est_color != 9.14


def test_a_brew_day_refresh_carries_a_batch_rows_marker(client, db_session, entered):
    batch = _create_batch(client, entered["id"])
    db_session.add(
        models.InventoryFermentable(
            batch_id=batch["id"], name="Added on planning", amount=0.1, color=20.0,
            color_source="entered",
        )
    )
    db_session.commit()

    response = client.put(f"/batches/{batch['id']}/status", json={"status": "brewing"})
    assert response.status_code == 200, response.text
    rows = _fermentables(db_session, batch["recipe_id"])
    assert rows["Added on planning"].color_source == "entered"


# --------------------------------------------------------------------------
# the helpers
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "old, source, new, expected",
    [
        (60.0, None, 60.0, None),  # unchanged legacy: still unknown
        (60.0, "beerxml", 60.0, "beerxml"),
        (60.0, None, 60.0 + 1e-12, None),  # float noise is not an edit
        (60.0, None, 80.52, "entered"),
        (None, None, 3.0, "entered"),
        (3.0, "brewfather", None, None),
        (None, None, None, None),
    ],
)
def test_colour_source_after_edit(old, source, new, expected):
    assert colour.colour_source_after_edit(old, source, new) == expected


def test_every_marker_fits_its_column():
    assert all(len(s) <= colour.COLOUR_SOURCE_LENGTH for s in colour.COLOUR_SOURCES)
    assert models.RecipeFermentable.__table__.c.color_source.type.length == 20
    assert models.InventoryFermentable.__table__.c.color_source.type.length == 20
    assert models.Recipes.__table__.c.est_color_source.type.length == 20
    with pytest.raises(ValueError):
        colour.colour_source_for(1.0, "guess")
