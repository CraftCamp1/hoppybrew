"""Cider recipes through the API (docs/beverage-types.md).

What these hold down:

- a juice is a fermentable measured in litres, with its gravity and its two
  flags, and all of it comes back;
- adding, changing and removing a juice, a sugar or a sweetener re-estimates
  the cider's OG, FG and ABV from its must, and sets no IBU and no colour;
- a beer with the same routes is estimated as before;
- a clone and a batch's own copy keep the juice columns;
- only a beer is exported as BeerXML;
- styles carry a beverage type: the list and the matcher can be narrowed to
  it, an import tags a style by its heading, and a custom style may name it.
"""

import pytest

import Database.Models as models
from modules.beverage_types import style_beverage_type
from modules.brewing_calculations import ABV_FACTOR

CIDER = {"name": "Dry Cider", "version": 1, "batch_size": 20.0, "beverage_type": "cider"}
BEER = {"name": "Pale Ale", "version": 1, "type": "All Grain", "batch_size": 20.0}

JUICE = {
    "name": "Apple juice",
    "type": "Juice",
    "amount": 20,
    "amount_is_weight": False,
    "potential": 1.050,
    "pasteurised": True,
    "has_preservatives": False,
}
SUGAR = {"name": "Table sugar", "type": "Sugar", "amount": 1, "yield_": 100}
LACTOSE = {
    "name": "Lactose", "type": "Sugar", "amount": 0.5, "yield_": 76, "not_fermentable": True,
}


def make(client, body):
    response = client.post("/recipes", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def add(client, recipe_id, segment, body):
    response = client.post(f"/recipes/{recipe_id}/ingredients/{segment}", json=body)
    assert response.status_code in (200, 201), response.text
    return response.json()


def read(client, recipe_id):
    response = client.get(f"/recipes/{recipe_id}")
    assert response.status_code == 200, response.text
    return response.json()


# --- the juice row -----------------------------------------------------------


def test_a_juice_row_keeps_its_litres_its_gravity_and_its_flags(client):
    cider = make(client, CIDER)
    add(client, cider["id"], "fermentables", JUICE)

    (row,) = read(client, cider["id"])["fermentables"]
    assert row["type"] == "Juice"
    assert row["amount"] == 20
    assert row["amount_is_weight"] is False
    assert row["potential"] == 1.05
    assert row["pasteurised"] is True
    assert row["has_preservatives"] is False


def test_a_row_that_says_nothing_about_them_has_them_unset(client):
    beer = make(client, BEER)
    add(client, beer["id"], "fermentables", {"name": "Pale malt", "amount": 5, "potential": 1.037})

    (row,) = read(client, beer["id"])["fermentables"]
    assert row["amount_is_weight"] is None
    assert row["pasteurised"] is None
    assert row["has_preservatives"] is None


def test_a_recipe_can_be_made_with_its_juice_in_one_request(client):
    cider = make(client, {**CIDER, "fermentables": [{**JUICE, "has_preservatives": True}]})

    (row,) = cider["fermentables"]
    assert row["amount_is_weight"] is False
    assert row["has_preservatives"] is True


# --- the estimate ------------------------------------------------------------


def test_adding_juice_estimates_the_cider_from_its_must(client):
    cider = make(client, CIDER)
    add(client, cider["id"], "fermentables", JUICE)

    recipe = read(client, cider["id"])
    assert recipe["est_og"] == 1.05
    assert recipe["est_fg"] == 1.0
    assert recipe["est_abv"] == round(0.05 * ABV_FACTOR, 2)
    # The brewer's own figures are never written by an estimate.
    assert recipe["og"] is None and recipe["fg"] is None and recipe["abv"] is None


def test_sugar_raises_the_og_and_a_sweetener_the_fg(client):
    cider = make(client, CIDER)
    add(client, cider["id"], "fermentables", JUICE)
    add(client, cider["id"], "fermentables", SUGAR)
    with_sugar = read(client, cider["id"])
    # (1000 + 383.9) / 20.62 = 67.1 points (tests/test_must.py)
    assert with_sugar["est_og"] == pytest.approx(1.0671, abs=0.0001)
    assert with_sugar["est_fg"] == 1.0

    add(client, cider["id"], "fermentables", LACTOSE)
    with_lactose = read(client, cider["id"])
    assert with_lactose["est_fg"] > 1.005
    assert with_lactose["est_og"] > with_lactose["est_fg"]


def test_changing_and_removing_a_row_re_estimates(client):
    cider = make(client, CIDER)
    juice = add(client, cider["id"], "fermentables", JUICE)

    response = client.put(
        f"/recipes/{cider['id']}/ingredients/fermentables/{juice['id']}",
        json={**JUICE, "potential": 1.060},
    )
    assert response.status_code == 200, response.text
    assert read(client, cider["id"])["est_og"] == 1.06

    response = client.delete(f"/recipes/{cider['id']}/ingredients/fermentables/{juice['id']}")
    assert response.status_code in (200, 204), response.text
    emptied = read(client, cider["id"])
    assert emptied["est_og"] is None and emptied["est_fg"] is None and emptied["est_abv"] is None


def test_a_cider_gets_no_ibu_and_no_colour(client):
    cider = make(client, CIDER)
    add(client, cider["id"], "fermentables", {**JUICE, "color": 5})
    add(client, cider["id"], "yeasts", {"name": "Cider yeast", "attenuation": 70})

    recipe = read(client, cider["id"])
    assert recipe["ibu"] is None
    assert recipe["est_color"] is None
    # The yeast's attenuation is a wort figure and does not enter it.
    assert recipe["est_fg"] == 1.0


def test_the_yeast_and_the_batch_size_do_not_move_a_ciders_figures(client):
    cider = make(client, CIDER)
    add(client, cider["id"], "fermentables", JUICE)
    before = read(client, cider["id"])

    response = client.patch(f"/recipes/{cider['id']}", json={"batch_size": 10})
    assert response.status_code == 200, response.text

    after = read(client, cider["id"])
    assert (after["est_og"], after["est_fg"], after["est_abv"]) == (
        before["est_og"], before["est_fg"], before["est_abv"],
    )
    assert after["ibu"] is None and after["est_color"] is None


def test_a_typed_fg_gives_the_abv_of_a_cider_that_stops_sweet(client):
    cider = make(client, CIDER)
    add(client, cider["id"], "fermentables", JUICE)

    response = client.patch(f"/recipes/{cider['id']}", json={"fg": 1.010})
    assert response.status_code == 200, response.text

    recipe = read(client, cider["id"])
    assert recipe["fg"] == 1.01
    assert recipe["est_fg"] == 1.0
    assert recipe["est_abv"] == round(0.04 * ABV_FACTOR, 2)


def test_a_beer_is_estimated_as_before(client):
    beer = make(client, {**BEER, "efficiency": 75})
    add(
        client, beer["id"], "fermentables",
        {"name": "Pale malt", "type": "Grain", "amount": 5, "potential": 1.037, "color": 3},
    )
    add(client, beer["id"], "yeasts", {"name": "Ale yeast", "attenuation": 75})

    recipe = read(client, beer["id"])
    # 5 kg x 37 ppg x 8.3454 x 75 % / 20 L = 57.9 points
    assert recipe["est_og"] == pytest.approx(1.0579, abs=0.0001)
    assert recipe["est_fg"] == pytest.approx(1.0145, abs=0.0001)
    assert recipe["est_color"] is not None


# --- copies ------------------------------------------------------------------


def test_a_clone_keeps_the_juice_columns(client):
    cider = make(client, CIDER)
    add(client, cider["id"], "fermentables", {**JUICE, "has_preservatives": True})

    response = client.post(f"/recipes/{cider['id']}/clone")
    assert response.status_code in (200, 201), response.text

    clone = read(client, response.json()["id"])
    assert clone["beverage_type"] == "cider"
    (row,) = clone["fermentables"]
    assert (row["amount_is_weight"], row["pasteurised"], row["has_preservatives"]) == (
        False, True, True,
    )
    assert clone["est_og"] == 1.05


def test_a_batchs_own_copy_keeps_the_juice_columns(client, db_session):
    cider = make(client, CIDER)
    add(client, cider["id"], "fermentables", {**JUICE, "has_preservatives": True})

    response = client.post(
        "/batches",
        json={
            "recipe_id": cider["id"], "batch_name": "Cider #1", "batch_number": 1,
            "batch_size": 20.0, "brewer": "Tester", "brew_date": "2026-12-21T10:00:00Z",
        },
    )
    assert response.status_code == 201, response.text

    (row,) = (
        db_session.query(models.InventoryFermentable)
        .filter(models.InventoryFermentable.batch_id == response.json()["id"])
        .all()
    )
    assert (row.amount_is_weight, row.pasteurised, row.has_preservatives) == (False, True, True)


# --- BeerXML -----------------------------------------------------------------


def test_only_a_beer_is_exported_as_beerxml(client):
    cider = make(client, CIDER)
    beer = make(client, BEER)

    refused = client.get(f"/recipes/{cider['id']}/export/beerxml")
    assert refused.status_code == 409
    assert "BeerXML" in refused.json()["detail"]
    assert client.get(f"/recipes/{beer['id']}/export/beerxml").status_code == 200

    both = client.post("/recipes/export/beerxml", json=[cider["id"], beer["id"]])
    assert both.status_code == 200, both.text
    assert "Pale Ale" in both.text
    assert "Dry Cider" not in both.text

    assert client.post("/recipes/export/beerxml", json=[cider["id"]]).status_code == 404


# --- styles ------------------------------------------------------------------


@pytest.mark.parametrize(
    "heading, expected",
    [
        ("Cider Styles", "cider"),
        ("cider style", "cider"),
        ("Traditional Perry", "cider"),
        ("Ale Styles", "beer"),
        ("", "beer"),
        (None, "beer"),
    ],
)
def test_a_style_is_typed_by_its_heading(heading, expected):
    assert style_beverage_type(heading) == expected


@pytest.fixture
def styles(db_session):
    rows = [
        models.BeerStyle(name="American IPA", abv_min=5.5, abv_max=7.5, ibu_min=40, ibu_max=70),
        models.BeerStyle(name="Blonde Ale", abv_min=3.8, abv_max=5.5),
        models.BeerStyle(name="Tannic Cider", abv_min=3, abv_max=10, beverage_type="cider"),
        models.BeerStyle(name="Fruited Cider", abv_min=3, abv_max=10, beverage_type="cider"),
    ]
    db_session.add_all(rows)
    db_session.commit()
    return {row.name: row.id for row in rows}


def test_a_style_written_without_a_type_is_a_beer_style(client, styles):
    by_name = {style["name"]: style for style in client.get("/beer-styles").json()}
    assert by_name["American IPA"]["beverage_type"] == "beer"
    assert by_name["Tannic Cider"]["beverage_type"] == "cider"


def test_the_style_list_can_be_narrowed_to_a_type(client, styles):
    names = lambda response: sorted(style["name"] for style in response.json())  # noqa: E731

    assert len(client.get("/beer-styles").json()) == 4
    assert names(client.get("/beer-styles?beverage_type=cider")) == [
        "Fruited Cider", "Tannic Cider",
    ]
    assert names(client.get("/beer-styles?beverage_type=beer")) == ["American IPA", "Blonde Ale"]
    assert client.get("/beer-styles?beverage_type=sake").status_code == 422


def test_the_matcher_compares_a_cider_with_cider_styles_only(client, styles):
    matched = client.get("/beer-styles/match-detailed?abv=6.5&beverage_type=cider")
    assert matched.status_code == 200, matched.text
    assert {match["style"]["name"] for match in matched.json()} == {
        "Tannic Cider", "Fruited Cider",
    }

    every = client.get("/beer-styles/match-detailed?abv=6.5")
    assert {"American IPA", "Tannic Cider"} <= {m["style"]["name"] for m in every.json()}

    suggested = client.get("/beer-styles/suggest?abv=6.5&beverage_type=beer")
    assert suggested.status_code == 200, suggested.text
    assert {match["style"]["name"] for match in suggested.json()} == {
        "American IPA", "Blonde Ale",
    }


def test_a_custom_style_may_name_its_type_and_is_a_beer_style_otherwise(client):
    cider = client.post("/beer-styles", json={"name": "House Scrumpy", "beverage_type": "cider"})
    assert cider.status_code == 201, cider.text
    assert cider.json()["beverage_type"] == "cider"

    beer = client.post("/beer-styles", json={"name": "House Bitter"})
    assert beer.status_code == 201, beer.text
    assert beer.json()["beverage_type"] == "beer"

    assert client.post(
        "/beer-styles", json={"name": "House Sake", "beverage_type": "sake"}
    ).status_code == 422
    # Set when the style is made: the update has no key for it.
    assert client.put(
        f"/beer-styles/{cider.json()['id']}", json={"beverage_type": "beer"}
    ).status_code == 422


def test_an_import_tags_a_style_by_its_heading(client, db_session):
    response = client.post(
        "/beer-styles/bulk-import",
        json={
            "source_name": "Test Cup",
            "styles": [
                {"name": "Dry Cider", "subcategory": "Cider Styles", "abv_min": 4, "abv_max": 8},
                {"name": "Golden Ale", "subcategory": "Ale Styles", "abv_min": 4, "abv_max": 5},
            ],
        },
    )
    assert response.status_code in (200, 201), response.text

    types = dict(db_session.query(models.BeerStyle.name, models.BeerStyle.beverage_type).all())
    assert types == {"Dry Cider": "cider", "Golden Ale": "beer"}


def test_an_import_that_names_the_drink_is_believed_over_the_heading(client, db_session):
    """The Styles page's CSV export writes the drink, so a file says the same
    in another install whatever its category column reads."""
    response = client.post(
        "/beer-styles/bulk-import",
        json={
            "source_name": "Test Cup",
            "styles": [
                {"name": "Keeved", "subcategory": "Farmhouse", "beverage_type": "cider"},
                {"name": "Cider Barrel Stout", "subcategory": "Cider cask ales", "beverage_type": "beer"},
                {"name": "Table Perry", "subcategory": "Perry"},
            ],
        },
    )
    assert response.status_code in (200, 201), response.text

    types = dict(db_session.query(models.BeerStyle.name, models.BeerStyle.beverage_type).all())
    assert types == {"Keeved": "cider", "Cider Barrel Stout": "beer", "Table Perry": "cider"}

    assert client.post(
        "/beer-styles/bulk-import",
        json={"source_name": "Test Cup", "styles": [{"name": "Nigori", "beverage_type": "sake"}]},
    ).status_code == 422


def test_a_second_import_changes_the_drink_only_when_it_names_one(client, db_session):
    def bring(style):
        response = client.post(
            "/beer-styles/bulk-import", json={"source_name": "Test Cup", "styles": [style]}
        )
        assert response.status_code in (200, 201), response.text
        db_session.expire_all()
        return db_session.query(models.BeerStyle).filter_by(name="Scrumpy").one()

    assert bring({"name": "Scrumpy", "subcategory": "Cider Styles"}).beverage_type == "cider"
    # A file of names and numbers, with no category: the row keeps what it is.
    kept = bring({"name": "Scrumpy", "abv_min": 6, "abv_max": 8})
    assert (kept.beverage_type, kept.subcategory, float(kept.abv_max)) == ("cider", "Cider Styles", 8.0)
    assert bring({"name": "Scrumpy", "beverage_type": "beer"}).beverage_type == "beer"


def test_the_csv_round_trip_keeps_a_cider_style_a_cider_style(client, db_session):
    """What the Styles page exports for a BJCP cider style, imported into an
    install that has never seen it: same drink, category, numbers and link."""
    exported = {
        "name": "Common Perry",
        "style_code": "C4A",
        "subcategory": "Perry",
        "beverage_type": "cider",
        "og_min": 1.05, "og_max": 1.06,
        "fg_min": 1.0, "fg_max": 1.02,
        "abv_min": 5, "abv_max": 8,
        "url": "https://www.bjcp.org/style/2025/C4/C4A/common-perry/",
    }
    response = client.post(
        "/beer-styles/bulk-import",
        json={"source_name": "BJCP Cider 2025", "styles": [exported]},
    )
    assert response.status_code in (200, 201), response.text

    row = db_session.query(models.BeerStyle).filter_by(name="Common Perry").one()
    assert (row.beverage_type, row.subcategory, row.style_code) == ("cider", "Perry", "C4A")
    assert (float(row.og_min), float(row.fg_max), float(row.abv_max)) == (1.05, 1.02, 8.0)
    assert row.source_url == exported["url"]
    assert row.ibu_min is None and row.color_min_srm is None
