"""Make it mine through the API: the plan of a recipe, and saving a version."""

import json
from datetime import date
from types import SimpleNamespace

import pytest

import Database.Models as models
from api import ai_tools
from Database.Models.stock_ledger import StockItem, StockTransaction, WantedItem
from Database.Models.Suppliers import ScrapingSupplier, SupplierProduct
from modules.make_it_mine import equivalents, offers, service
from Services import currency_service


@pytest.fixture(autouse=True)
def no_exchange_rates_from_outside(monkeypatch):
    service = currency_service.CurrencyService()
    monkeypatch.setattr(service, "_fetch_ecb_rate", lambda currency: None)
    monkeypatch.setattr(currency_service, "_currency_service", service)


def _product(shop, name, sub, price, **more):
    return SupplierProduct(
        supplier_id=shop.id,
        name=name,
        product_url=f"https://shop.example/{shop.id}/{abs(hash(name))}",
        price=price,
        currency=shop.currency,
        taxonomy_category=more.pop("taxonomy_category", "ingredients"),
        taxonomy_subcategory=sub,
        **more,
    )


@pytest.fixture
def world(db_session):
    near = ScrapingSupplier(
        name="Near Shop", website_url="https://near.example", country_code="SK", currency="EUR",
        delivery={"tiers": [{"up_to_kg": 5, "price": 3.95}, {"up_to_kg": 10, "price": 4.3}],
                  "malt_max_kg": 8},
    )
    far = ScrapingSupplier(
        name="Far Shop", website_url="https://far.example", country_code="HU", currency="HUF",
    )
    shut = ScrapingSupplier(
        name="Closed Shop", website_url="https://shut.example", country_code="CZ", currency="EUR",
        is_active=False,
    )
    db_session.add_all([near, far, shut])
    db_session.flush()
    kilo = {"package_size": "1kg", "package_unit": "kg", "package_size_value": 1000}
    db_session.add_all([
        _product(near, "Slad Plzeňský", "malts", 1.25, **kilo),
        _product(near, "Slad karamelový 300", "malts", 1.9, **kilo),
        _product(near, "Kandizovaný cukor hnedý 500 g", "sugars-extracts", 4.4),
        _product(near, "Žatecký červeňák 2019, 100 g", "hops", 2.3, alpha_acid=3.2),
        _product(near, "Beerkit Pilsner Malt 1.7 kg", "malts", 19.9),
        _product(near, "Pilsner glass", "glassware", 5, taxonomy_category="dispensing"),
        _product(far, "Weyermann® pilseni maláta (EBC: 3-5)", "malts", 1000),
        _product(far, "LalBrew® Abbaye belga apátsági ale élesztő, 11 g", "yeast", 1790),
        _product(shut, "Pilsner malt 1 kg", "malts", 0.1),
    ])
    recipe = models.Recipes(
        name="Abbey Dubbel", is_batch=False, batch_size=20.0, boil_size=25.0, efficiency=75.0,
        og=1.063, fg=1.012, est_og=1.063, ibu=25, taste_notes="Theirs", brewer="Somebody",
        shared_source={"name": "Abbey Dubbel", "author": "Somebody", "licence": "CC-BY-4.0"},
        fermentables=[
            models.RecipeFermentable(name="Pilsner Malt", type="Grain", amount=5.0, color=1.8, yield_=81),
            models.RecipeFermentable(name="Candi Syrup, D-90", type="Sugar", amount=0.45, color=90, yield_=78),
        ],
        hops=[
            models.RecipeHop(name="Saaz", amount=30.0, alpha=3.5, use="Boil", form="Pellet", time=60),
            models.RecipeHop(name="Saaz", amount=20.0, alpha=3.5, use="Boil", form="Pellet", time=10),
        ],
        yeasts=[models.RecipeYeast(name="Belgian High Gravity", laboratory="Wyeast", product_id="3787",
                                   form="Liquid", amount=1, attenuation=76)],
        miscs=[models.RecipeMisc(name="Grandmother's secret", type="Spice", use="Boil", amount=3)],
    )
    shelf = StockItem(name="Pilsner Malt", category="fermentable", default_unit="g")
    db_session.add_all([recipe, shelf, StockItem(name="Saaz", category="hop", default_unit="g")])
    db_session.flush()
    db_session.add(StockTransaction(
        stock_item_id=shelf.id, transaction_type="purchase", quantity=8800, unit="g",
    ))
    db_session.commit()
    return SimpleNamespace(recipe=recipe.id, near=near.id, far=far.id, shut=shut.id, shelf=shelf.id)


def _plan(client, world):
    response = client.get(f"/recipes/{world.recipe}/make-it-mine")
    assert response.status_code == 200, response.text
    return response.json()


def test_every_line_of_the_recipe_is_in_one_need(client, world):
    plan = _plan(client, world)
    needs = {need["id"]: need for need in plan["needs"]}
    assert list(needs) == [
        "fermentable:pilsner", "fermentable:candi-syrup-dark", "hop:saaz", "yeast:westmalle",
        "misc:~grandmother s secret",
    ]
    # Two additions of one hop come out of one bag.
    assert len(needs["hop:saaz"]["lines"]) == 2
    rows = [row["id"] for part in ("fermentables", "hops", "yeasts", "miscs") for row in plan["recipe"][part]]
    assert sum(len(need["lines"]) for need in plan["needs"]) == len(rows)
    # Every option leads to a group that is in the answer.
    for need in plan["needs"]:
        assert need["options"][0]["fit"] == "same"
        for option in need["options"]:
            assert {part["group"] for part in option["parts"]} <= set(plan["groups"])


def test_offers_are_ingredients_of_open_shops_in_euros(client, world):
    groups = _plan(client, world)["groups"]
    pilsner = groups["fermentable:pilsner"]["offers"]
    assert [(o["shop_id"], o["pack"], o["price"]) for o in pilsner] == [
        (world.near, 1.0, 1.25), (world.far, 1.0, 2.6),
    ]
    # No size anywhere: sold by the kilogram.
    assert [o["loose"] for o in pilsner] == [False, True]
    candi = groups["fermentable:candi-dark"]["offers"]
    assert [(o["pack"], o["price"]) for o in candi] == [(0.5, 4.4)]
    saaz = groups["hop:saaz"]["offers"][0]
    assert (saaz["pack"], saaz["alpha"], saaz["old"]) == (100.0, 3.2, True)


def test_a_swap_can_be_two_ingredients(client, world):
    plan = _plan(client, world)
    syrup = next(need for need in plan["needs"] if need["id"] == "fermentable:candi-syrup-dark")
    options = {option["id"]: option for option in syrup["options"]}
    both = options["candi-dark+special-b"]
    assert [part["group"] for part in both["parts"]] == ["fermentable:candi-dark", "fermentable:special-b"]
    assert both["fit"] == "close" and both["note"]
    assert plan["groups"]["fermentable:special-b"]["offers"][0]["name"] == "Slad karamelový 300"


def test_the_shelf_is_shown_in_the_units_of_the_recipe(client, world):
    groups = _plan(client, world)["groups"]
    assert groups["fermentable:pilsner"]["stock"] == [
        {"stock_item_id": world.shelf, "name": "Pilsner Malt", "amount": 8.8, "unit": "kg",
         "best_before": None}
    ]
    assert groups["hop:saaz"]["stock"] == []  # an item with nothing left


def test_shops_come_with_their_delivery(client, world):
    shops = {shop["id"]: shop for shop in _plan(client, world)["shops"]}
    assert set(shops) == {world.near, world.far}
    assert shops[world.near]["delivery"] == {
        "tiers": [{"up_to_kg": 5, "price": 3.95}, {"up_to_kg": 10, "price": 4.3}],
        "free_from": None, "malt_max_kg": 8,
    }
    assert shops[world.far]["delivery"] is None


def test_a_brewed_copy_a_cider_and_a_recipe_without_a_size_are_refused(client, world, db_session):
    recipe = db_session.get(models.Recipes, world.recipe)
    recipe.is_batch = True
    db_session.commit()
    assert client.get(f"/recipes/{world.recipe}/make-it-mine").status_code == 409
    recipe.is_batch, recipe.beverage_type = False, "cider"
    db_session.commit()
    assert client.get(f"/recipes/{world.recipe}/make-it-mine").status_code == 409
    recipe.beverage_type, recipe.batch_size = "beer", None
    db_session.commit()
    assert client.get(f"/recipes/{world.recipe}/make-it-mine").status_code == 400
    assert client.get("/recipes/999999/make-it-mine").status_code == 404


def _body(world, **changes):
    return {
        "name": "My Dubbel",
        "batch_size": 25,
        "boil_size": 31.25,
        "fermentables": [
            {"name": "Pilsner Malt", "type": "Grain", "amount": 6.25, "color": 1.8, "yield_": 81,
             "stock_item_id": world.shelf},
            {"name": "Candi sugar, brown", "type": "Sugar", "amount": 0.42, "color": 60, "yield_": 98},
        ],
        "hops": [{"name": "Saaz", "amount": 62.5, "alpha": 3.2, "use": "Boil", "form": "Pellet", "time": 60}],
        "yeasts": [{"name": "LalBrew Abbaye", "form": "Dry", "amount": 2, "attenuation": 80}],
        "miscs": [],
        "shopping": [
            {"name": "Pilsner malt", "category": "fermentable", "quantity": 7, "unit": "pkg",
             "supplier_id": world.near, "estimated_cost": 8.75},
            {"name": "Delivery from Near Shop", "category": "shipping", "quantity": 1,
             "supplier_id": world.near, "estimated_cost": 4.3},
        ],
        **changes,
    }


def test_saving_makes_a_recipe_of_your_own(client, world, db_session):
    response = client.post(f"/recipes/{world.recipe}/make-it-mine", json=_body(world))
    assert response.status_code == 201, response.text
    saved = response.json()
    mine = saved["recipe"]
    assert saved["shopping_rows"] == 2
    assert (mine["name"], mine["batch_size"], mine["boil_size"]) == ("My Dubbel", 25, 31.25)
    assert mine["made_from"] == {"id": world.recipe, "name": "Abbey Dubbel"}
    # Figures of the new amounts, none of the original's.
    assert mine["og"] is None and mine["fg"] is None and mine["taste_notes"] is None
    assert 1.05 < mine["est_og"] < 1.08 and mine["ibu"] and mine["est_color"]
    # The licence asks for the credit, also on a changed copy.
    assert mine["shared_source"]["author"] == "Somebody"
    rows = db_session.query(WantedItem).filter_by(recipe_id=mine["id"]).order_by(WantedItem.id).all()
    assert [(row.custom_name, row.category, row.status, float(row.estimated_cost)) for row in rows] == [
        ("Pilsner malt", "fermentable", "wanted", 8.75),
        ("Delivery from Near Shop", "shipping", "wanted", 4.3),
    ]
    assert rows[0].reason == "For My Dubbel" and rows[0].ordered_from_supplier_id == world.near
    # The shopping list can show them, and the original is as it was.
    assert client.get("/inventory/wanted").status_code == 200
    original = client.get(f"/recipes/{world.recipe}").json()
    assert (original["og"], original["batch_size"], original["made_from"]) == (1.063, 20, None)


@pytest.mark.parametrize(
    ("changes", "status"),
    [
        ({"name": "Abbey Dubbel"}, 400),
        ({"name": "  "}, 422),
        ({"batch_size": 0}, 422),
        ({"made_from_recipe_id": 1}, 422),
        ({"shopping": [{"name": "Malt", "category": "fermentable", "quantity": 1, "supplier_id": 9999}]}, 409),
        ({"shopping": [{"name": "Malt", "category": "fermentable", "quantity": 1, "product_id": 9999}]}, 409),
        ({"shopping": [{"name": "Malt", "category": "discount", "quantity": 1}]}, 422),
    ],
)
def test_a_refused_save_leaves_nothing_behind(client, world, db_session, changes, status):
    before = db_session.query(models.Recipes).count()
    response = client.post(f"/recipes/{world.recipe}/make-it-mine", json=_body(world, **changes))
    assert response.status_code == status, response.text
    assert db_session.query(models.Recipes).count() == before
    assert db_session.query(WantedItem).count() == 0


def test_the_figures_shown_are_the_figures_saved(client, world, db_session):
    body = _body(world)
    draft = {key: body[key] for key in ("batch_size", "fermentables", "hops", "yeasts", "miscs")}
    before = db_session.query(models.Recipes).count()
    response = client.post(f"/recipes/{world.recipe}/make-it-mine/figures", json=draft)
    assert response.status_code == 200, response.text
    figures = response.json()
    assert db_session.query(models.Recipes).count() == before
    # The original from its ingredients, not the 1.063 and 25 IBU it came with.
    assert figures["original"]["og"] not in (None, 1.063) and figures["original"]["ibu"] != 25

    mine = client.post(f"/recipes/{world.recipe}/make-it-mine", json=body).json()["recipe"]
    yours = figures["yours"]
    assert (yours["og"], yours["fg"], yours["abv"]) == (mine["est_og"], mine["est_fg"], mine["est_abv"])
    assert yours["ibu"] == pytest.approx(mine["ibu"], abs=0.01)
    assert yours["srm"] == pytest.approx(mine["est_color"], abs=0.01)


def test_a_syrup_without_a_yield_still_counts(client, world, db_session):
    body = _body(world)
    draft = {key: body[key] for key in ("batch_size", "fermentables", "hops", "yeasts", "miscs")}
    url = f"/recipes/{world.recipe}/make-it-mine/figures"
    known = client.post(url, json=draft).json()["original"]["og"]
    syrup = db_session.query(models.RecipeFermentable).filter_by(name="Candi Syrup, D-90").one()
    syrup.yield_ = None
    db_session.commit()
    assert client.post(url, json=draft).json()["original"]["og"] == known


def test_what_a_supermarket_sells_is_marked(client, world):
    groups = _plan(client, world)["groups"]
    assert groups["fermentable:sugar-white"]["grocery"] is True
    assert groups["fermentable:pilsner"]["grocery"] is False


def test_deleting_the_original_keeps_the_version(client, world):
    mine = client.post(f"/recipes/{world.recipe}/make-it-mine", json=_body(world)).json()["recipe"]
    assert client.delete(f"/recipes/{world.recipe}").status_code == 204
    kept = client.get(f"/recipes/{mine['id']}")
    assert kept.status_code == 200 and kept.json()["made_from"] is None


def test_a_copy_of_a_version_is_not_made_from_anything(client, world):
    mine = client.post(f"/recipes/{world.recipe}/make-it-mine", json=_body(world)).json()["recipe"]
    copy = client.post(f"/recipes/{mine['id']}/clone")
    assert copy.status_code == 201 and copy.json()["made_from"] is None


def test_a_shop_takes_delivery_prices_and_sorts_them(client, world):
    terms = {"tiers": [{"price": 18}, {"up_to_kg": 30, "price": 9}, {"up_to_kg": 10, "price": 5.5}],
             "free_from": 120}
    response = client.put(f"/suppliers/{world.far}", json={"delivery": terms})
    assert response.status_code == 200, response.text
    assert [tier["up_to_kg"] for tier in response.json()["delivery"]["tiers"]] == [10, 30, None]
    twice = {"tiers": [{"up_to_kg": 5, "price": 1}, {"up_to_kg": 5, "price": 2}]}
    assert client.put(f"/suppliers/{world.far}", json={"delivery": twice}).status_code == 422
    assert client.put(f"/suppliers/{world.far}", json={"delivery": {"tiers": []}}).status_code == 422
    assert client.put(f"/suppliers/{world.far}", json={"delivery": None}).json()["delivery"] is None


def test_a_shop_says_where_it_delivers(client, world, db_session):
    def put(countries):
        return client.put(f"/suppliers/{world.far}", json={"delivers_to": countries})

    assert client.get(f"/suppliers/{world.far}").json()["delivers_to"] is None
    assert put(["hu", " SK", "HU"]).json()["delivers_to"] == ["HU", "SK"]
    shops = {shop["id"]: shop for shop in _plan(client, world)["shops"]}
    assert shops[world.far]["delivers_to"] == ["HU", "SK"]
    assert shops[world.near]["delivers_to"] is None
    # Nowhere is an answer too: a shop that is only a counter.
    assert put([]).json()["delivers_to"] == []
    for wrong in (["Slovakia"], ["S1"], "SK", [None]):
        assert put(wrong).status_code == 422
    assert put(None).json()["delivers_to"] is None
    db_session.get(ScrapingSupplier, world.far).delivers_to = {"SK": True}
    db_session.commit()
    assert client.get(f"/suppliers/{world.far}").json()["delivers_to"] is None


def test_unreadable_delivery_prices_read_as_none(client, world, db_session):
    db_session.get(ScrapingSupplier, world.near).delivery = {"tiers": "by hand"}
    db_session.commit()
    assert client.get(f"/suppliers/{world.near}").json()["delivery"] is None
    assert {s["delivery"] is None for s in _plan(client, world)["shops"]} == {True}


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("US-05 BBE 03.2028", date(2028, 3, 31)),
        ("M47 10g BBE122025", date(2025, 12, 31)),
        ("T-58 11.5g BBE04.24", date(2024, 4, 30)),
        ("SafLager S-23 11,5g 09.2024", date(2024, 9, 30)),
        ("BBE 13.2024", None),
        ("LalBrew Abbaye, 11 g", None),
    ],
)
def test_the_best_before_month_in_a_name(name, expected):
    assert offers.best_before_in(name) == expected


def test_the_ai_hears_what_is_for_sale_but_not_where_or_for_how_much(db_session, world):
    context = ai_tools.Context(user_id=None, chat_id=1)
    text, failed = ai_tools.run(db_session, context, "what_can_be_bought", {"recipe_id": world.recipe})
    assert not failed, text
    for secret in ("Shop", "shop.example", "EUR", "price", "1.25"):
        assert secret not in text, secret
    rows = {row["name"]: row for row in json.loads(text)["ingredients"]}
    pilsner = rows["Pilsner Malt"]
    assert pilsner["for_sale"] is True
    assert pilsner["in_stock"] == [{"name": "Pilsner Malt", "amount": 8.8, "unit": "kg"}]
    syrup = rows["Candi Syrup, D-90"]
    assert syrup["for_sale"] is False
    assert any(option["for_sale"] for option in syrup["replacements"])
    assert {option["how_near"] for option in syrup["replacements"]} <= {"close", "makeshift"}
    assert rows["Grandmother's secret"] == {
        "name": "Grandmother's secret", "kind": "misc", "known_to_the_app": False, "for_sale": False,
    }


def test_the_ai_is_told_why_a_recipe_cannot_be_converted(db_session, world):
    context = ai_tools.Context(user_id=None, chat_id=1)
    text, failed = ai_tools.run(db_session, context, "what_can_be_bought", {"recipe_id": 999999})
    assert failed and "error in the app" not in text


@pytest.mark.parametrize("kind", ["fermentable", "hop", "yeast", "misc"])
def test_every_group_of_the_table_can_be_shown(kind):
    """Some makers state no attenuation, temperature or alpha acid for a product."""
    entries = equivalents.table()[f"{kind}s"]
    assert entries
    for entry in entries:
        service._describe(kind, entry["key"], entry["name"])
        service._options(kind, entry["key"])


def test_a_plan_with_a_yeast_whose_attenuation_nobody_states(client, db_session):
    recipe = models.Recipes(
        name="Clean Ale", is_batch=False, batch_size=20.0, boil_size=25.0, efficiency=75.0,
        fermentables=[models.RecipeFermentable(name="Pale Malt", type="Grain", amount=5.0, color=3, yield_=80)],
        yeasts=[models.RecipeYeast(name="LalBrew London", amount=11, attenuation=70)],
    )
    db_session.add(recipe)
    db_session.commit()
    answer = client.get(f"/recipes/{recipe.id}/make-it-mine")
    assert answer.status_code == 200, answer.text
    group = {g["key"]: g for g in answer.json()["groups"].values()}["lalbrew-london"]
    assert group["attenuation"] is None and group["temp_low"] is None


def test_what_was_bought_for_a_version_is_in_stock_for_its_batch(client, world, db_session):
    """The shop's name is not the recipe's, and the delivery still counts."""
    malt = db_session.query(SupplierProduct).filter_by(name="Slad Plzeňský").one()
    hop = db_session.query(SupplierProduct).filter(SupplierProduct.name.like("Žatecký%")).one()
    body = _body(world, shopping=[
        {"name": malt.name, "category": "fermentable", "quantity": 7, "unit": "pkg", "product_id": malt.id,
         "supplier_id": world.near},
        {"name": hop.name, "category": "hop", "quantity": 1, "unit": "pkg", "product_id": hop.id,
         "supplier_id": world.near},
    ])
    # The malt of the body is taken from the shelf: that link stays the one that counts.
    second = {"name": "Pilsner", "type": "Grain", "amount": 1, "color": 1.8, "yield_": 81}
    body["fermentables"].append(second)
    mine = client.post(f"/recipes/{world.recipe}/make-it-mine", json=body).json()["recipe"]

    batch = client.post("/batches", json={
        "recipe_id": mine["id"], "batch_name": "One", "batch_number": 1, "batch_size": 25,
        "brewer": "Me", "brew_date": "2026-12-25T10:00:00Z",
    }).json()
    linked = db_session.get(models.Batches, batch["id"]).ingredient_sourcing
    assert linked == {"fermentable": {"Pilsner": malt.id}, "hop": {"Saaz": hop.id}}

    for row in db_session.query(WantedItem).filter_by(recipe_id=mine["id"], category="hop"):
        assert client.post(f"/inventory/wanted/{row.id}/order", json={"supplier_id": world.near}).status_code == 200
        got = client.post(f"/inventory/wanted/{row.id}/receive", json={
            "received_quantity": 100, "unit": "g", "unit_cost": 0.023, "create_stock_item": True,
        })
        assert got.status_code == 200, got.text
    stock = {line["name"]: line for line in client.get(f"/batches/{batch['id']}/stock").json()}
    assert (stock["Saaz"]["on_hand"], stock["Saaz"]["matched_by"]) == (100, "product")


def test_a_batch_of_a_recipe_nothing_was_bought_for_has_no_links(client, world, db_session):
    batch = client.post("/batches", json={
        "recipe_id": world.recipe, "batch_name": "One", "batch_number": 1, "batch_size": 20,
        "brewer": "Me", "brew_date": "2026-12-25T10:00:00Z",
    }).json()
    assert db_session.get(models.Batches, batch["id"]).ingredient_sourcing is None
