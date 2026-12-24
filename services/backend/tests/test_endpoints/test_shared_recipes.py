"""Shared recipes through the API: browse, copy to my recipes, share mine.

The public collection is a stand-in for the network (``Site`` in
``tests/shared_recipes_site.py``), built from the same fixture
files the format's contract is held to.
"""

import json
import re
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest

import Database.Models as models
from config import settings
from modules import recipe_service
from modules import shared_recipe_format as fmt
from modules import shared_recipes as library
from shared_recipes_site import BASE, FIXTURES, Site

PAGES = "https://hoppybrew.github.io/recipes/"


@pytest.fixture
def site(monkeypatch):
    site = Site()
    get = site.get
    monkeypatch.setattr(settings, "SHARED_RECIPES_URL", PAGES)
    monkeypatch.setattr(
        library, "_http_get", lambda url, headers: get(url.replace(PAGES, BASE, 1), headers)
    )
    library.clear_cache()
    yield site
    library.clear_cache()


@pytest.fixture
def styles(db_session):
    """Two guidelines with a style of the same name, and a cider guideline."""
    sources = {}
    for name in ("World Beer Cup 2026", "Brewers Association 2025", "BJCP Cider 2025"):
        sources[name] = models.StyleGuidelineSource(name=name)
        db_session.add(sources[name])
    db_session.flush()
    rows = {}
    for source, name, code, kind in (
        ("World Beer Cup 2026", "American-Style Pale Ale", "57", "beer"),
        ("Brewers Association 2025", "American-style  pale ale", None, "beer"),
        ("BJCP Cider 2025", "Plain Cider", "C1A", "cider"),
        ("World Beer Cup 2026", "Common Cider", None, "beer"),
    ):
        row = models.BeerStyle(
            guideline_source_id=sources[source].id, name=name, style_code=code, beverage_type=kind
        )
        db_session.add(row)
        rows[source, name] = row
    db_session.commit()
    return {key: row.id for key, row in rows.items()}


def copy(client, slug):
    response = client.post(f"/shared-recipes/{slug}/copy")
    assert response.status_code == 201, response.text
    return response.json()


def share(client, recipe_id, **choices):
    response = client.post(f"/recipes/{recipe_id}/share", json=choices)
    assert response.status_code == 200, response.text
    return response.json()


def make(client, **changes):
    body = {
        "name": "My Own Ale", "type": "All Grain", "batch_size": 20, "boil_time": 60,
        "efficiency": 70, "notes": "Secret: ask Karen about the water.",
        "taste_notes": "Private tasting words", "brewer": None,
        "fermentables": [{
            "name": "Pale ale malt", "type": "Grain", "amount": 5, "yield_": 80, "color": 3,
            "supplier": "Corner Shop", "cost_per_unit": 1.23, "lot_number": "LOT9",
            "notes": "From the cellar",
        }],
        "hops": [
            {"name": "Cascade", "amount": 30, "alpha": 6, "form": "Pellet", "use": "Boil",
             "time": 60, "inventory": 77},
            {"name": "Cascade", "amount": 50, "alpha": 6, "form": "Pellet", "use": "Dry Hop", "time": 4},
        ],
        "yeasts": [{"name": "Ale yeast", "type": "Ale", "form": "Dry", "amount": 1, "attenuation": 78}],
        **changes,
    }
    response = client.post("/recipes", json=body)
    assert response.status_code == 201, response.text
    return response.json()


# --- browse ------------------------------------------------------------------


def test_the_list(client, site):
    body = client.get("/shared-recipes").json()
    assert (body["status"], body["total"], len(body["items"])) == ("fresh", 5, 5)
    assert body["fetched_at"]
    body = client.get("/shared-recipes", params={"beverage_type": "cider", "sort": "name"}).json()
    assert [i["name"] for i in body["items"]] == ["Orchard Gate Medium Cider", "Warm Scarf Ginger Cider"]
    assert client.get("/shared-recipes", params={"sort": "price"}).status_code == 422


def test_off_and_out_of_reach_are_answers_not_errors(client, site, monkeypatch):
    site.down = OSError()
    body = client.get("/shared-recipes")
    assert (body.status_code, body.json()["status"]) == (200, "unavailable")
    assert client.get("/shared-recipes/backyard-pale-ale").status_code == 503

    monkeypatch.setattr(settings, "SHARED_RECIPES_URL", "")
    body = client.get("/shared-recipes")
    assert (body.status_code, body.json()["status"]) == (200, "off")
    for answer in (
        client.get("/shared-recipes/backyard-pale-ale"),
        client.post("/shared-recipes/backyard-pale-ale/copy"),
    ):
        assert (answer.status_code, answer.json()["detail"]) == (
            409, "Shared recipes are switched off on this server.")


def test_one_recipe(client, site):
    body = client.get("/shared-recipes/orchard-gate-medium-cider").json()
    assert body["url"] == PAGES + "#orchard-gate-medium-cider"
    assert body["recipe"]["licence"] == "CC-BY-4.0"
    assert (body["og"], body["fg"]) == (body["recipe"]["calculated"]["og"], 1.0)
    assert client.get("/shared-recipes/none").status_code == 404
    site.files["recipes/backyard-pale-ale.json"] = b"broken"
    assert client.get("/shared-recipes/backyard-pale-ale").status_code == 502


# --- copy --------------------------------------------------------------------


@pytest.mark.parametrize("slug", [
    "backyard-pale-ale", "candle-light-tripel", "meadow-blonde-ale",
    "orchard-gate-medium-cider", "warm-scarf-ginger-cider",
])
def test_a_copy_has_the_figures_of_the_original(client, site, slug):
    figures = client.get(f"/shared-recipes/{slug}").json()["recipe"]["calculated"]
    recipe = client.get(f"/recipes/{copy(client, slug)['id']}").json()
    assert round(recipe["est_og"], 4) == figures["og"]
    assert round(recipe["est_fg"], 4) == figures["fg"]
    assert round(recipe["est_abv"], 2) == figures["abv_percent"]
    if recipe["beverage_type"] == "cider":
        assert recipe["ibu"] is None and recipe["est_color"] is None
    else:
        assert round(recipe["ibu"], 1) == figures["ibu"]
        assert round(recipe["est_color"] * 1.97, 1) == figures["colour_ebc"]


@pytest.mark.parametrize("slug", ["backyard-pale-ale", "warm-scarf-ginger-cider"])
def test_the_page_shows_what_the_copy_will_be(client, site, slug):
    preview = client.get(f"/shared-recipes/{slug}").json()["preview"]
    recipe = copy(client, slug)
    for part in ("fermentables", "hops", "yeasts", "miscs"):
        assert len(preview[part]) == len(recipe[part])
        for shown, row in zip(preview.pop(part), recipe[part]):
            assert {key: row[key] for key in shown} == pytest.approx(shown)
    for key, value in preview.items():
        assert recipe[key] == (value if isinstance(value, str) else pytest.approx(value, abs=0.05)), key


@pytest.mark.parametrize("slug", ["backyard-pale-ale", "orchard-gate-medium-cider", "warm-scarf-ginger-cider"])
def test_nothing_of_a_recipe_is_lost_on_the_way_through(client, site, db_session, slug):
    """File -> recipe in the database -> file: the same file."""
    original = fmt.as_document(library.get_recipe(slug).recipe)
    row = recipe_service.get_recipe(db_session, copy(client, slug)["id"])
    again = fmt.as_document(fmt.document_from_recipe(
        row, author=original["author"], description=original["description"],
        brewed=original["brewed"] == "yes", today=date.fromisoformat(original["date_added"]),
        include_notes=True,
    ))
    assert again == original


def test_every_key_of_the_format_survives(client, site, db_session):
    """The same with a recipe that uses every key the format has."""
    document = site.files["recipes/backyard-pale-ale.json"]
    document.update({
        "method": "Partial Mash",
        "targets": {"og": 1.051, "fg": 1.013},
        "fermentables": [{
            "name": "Malt", "type": "Grain", "amount_kg": 4.55, "colour_ebc": 7.5, "yield_percent": 80.5,
            "potential_sg": 1.0371, "origin": "Germany", "not_fermentable": True, "notes": "One.\nTwo.",
        }, {"name": "Extract", "type": "Dry Extract", "amount_kg": 0.5, "potential_sg": 1.044}],
        "hops": [
            {"name": "A", "amount_g": 10.5, "alpha_percent": 5.5, "beta_percent": 4.5, "form": "Leaf",
             "origin": "USA", "use": "First Wort", "time_min": 60, "notes": "n"},
            {"name": "B", "amount_g": 10, "use": "Mash"},
            {"name": "C", "amount_g": 10, "use": "Dry Hop", "days": 1},
            {"name": "D", "amount_g": 10, "use": "Dry Hop", "days": 3.5},
            {"name": "E", "amount_g": 10, "alpha_percent": 5, "use": "Whirlpool", "time_min": 0},
        ],
        "miscs": [
            {"name": "G", "type": "Water Agent", "use": "Mash", "amount_g": 2.25,
             "time_min": 60, "purpose": "p", "notes": "n"},
            {"name": "M", "type": "Acid", "use": "Whirlpool", "amount_ml": 12},
            {"name": "I", "type": "Other", "amount_items": 1},
        ],
        "yeasts": [
            {"name": "Y", "laboratory": "Lab", "product_id": "L1", "type": "Lager", "form": "Liquid",
             "amount_g": 11.5, "attenuation_percent": 77.5, "min_temperature_c": 9, "max_temperature_c": 14.5,
             "flocculation": "High", "add_to_secondary": True, "notes": "n"},
            {"name": "Z"},
        ],
        "mash": {"name": "Two steps", "steps": [{"name": "Rest", "temperature_c": 63.5, "time_min": 40}]},
        "water": {"calcium_ppm": 50.5},
        "fermentation": {"primary": {"days": 7, "temperature_c": 18.5}, "secondary": {"days": 3},
                         "conditioning": {"days": 14, "temperature_c": 2}},
        "carbonation": {"co2_volumes": 2.45},
        "based_on": {"name": "Old", "author": "Someone", "licence": "CC-BY-4.0", "url": "https://example.org/#old"},
    })
    document.pop("calculated")
    schema = json.loads((FIXTURES / "recipe.schema.json").read_text())
    assert set(schema["properties"]) - set(document) == {"calculated"}
    for part in ("fermentables", "hops", "miscs", "yeasts"):
        used = {key for row in document[part] for key in row}
        left = set(schema["properties"][part]["items"]["properties"]) - used
        assert left <= {"amount_l", "pasteurised", "contains_preservatives", "time_min", "amount_packages"}, part
    document["calculated"] = {"og": 1.0, "fg": 1.0, "abv_percent": 0}
    original = fmt.as_document(library.get_recipe("backyard-pale-ale").recipe)
    row = recipe_service.get_recipe(db_session, copy(client, "backyard-pale-ale")["id"])
    again = fmt.as_document(fmt.document_from_recipe(
        row, author=original["author"], description=original["description"], brewed=False,
        today=date.fromisoformat(original["date_added"]), include_notes=True,
        based_on=row.shared_source["based_on"],
    ))
    assert again == original


def test_a_copy_carries_its_credit(client, site, db_session):
    recipe = copy(client, "backyard-pale-ale")
    assert recipe["brewer"] == "HoppyBrew"
    source = recipe["shared_source"]
    assert {k: source[k] for k in ("name", "author", "licence", "url", "slug", "copied_on")} == {
        "name": "Backyard Pale Ale", "author": "HoppyBrew", "licence": "CC-BY-4.0",
        "url": PAGES + "#backyard-pale-ale", "slug": "backyard-pale-ale",
        "copied_on": date.today().isoformat(),
    }
    assert source["mash"]["steps"][0]["temperature_c"] == 66
    assert source["water"]["sulfate_ppm"] == 200
    assert source["description"].startswith("A plain, bright pale ale")
    assert recipe["carbonation_used"] == "2.5 volumes CO2"
    dry = [hop for hop in recipe["hops"] if hop["use"] == "Dry Hop"]
    assert [(hop["time"], hop["display_time"]) for hop in dry] == [(4, "4 days")]
    # Not "brewed snapshot of": that link means another thing.
    assert recipe["origin_recipe_id"] is None and recipe["is_batch"] is False


def test_the_credit_survives_editing_and_goes_with_a_clone_and_a_batch(client, site):
    recipe = copy(client, "backyard-pale-ale")
    client.patch(f"/recipes/{recipe['id']}", json={"brewer": "Me", "name": "Mine", "notes": ""})
    assert client.get(f"/recipes/{recipe['id']}").json()["shared_source"] == recipe["shared_source"]
    clone = client.post(f"/recipes/{recipe['id']}/clone").json()
    assert client.get(f"/recipes/{clone['id']}").json()["shared_source"] == recipe["shared_source"]
    batch = client.post("/batches", json={
        "recipe_id": recipe["id"], "batch_name": "B", "batch_number": 1, "batch_size": 20,
        "brewer": "Me", "brew_date": "2026-12-22T10:00:00",
    }).json()
    snapshot = client.get(f"/recipes/{batch['recipe_id']}").json()
    assert snapshot["is_batch"] is True
    assert snapshot["shared_source"] == recipe["shared_source"]


def test_a_client_cannot_write_the_credit(client, site):
    recipe = copy(client, "backyard-pale-ale")
    for body in ({"shared_source": None}, {"shared_source": {"author": "Me"}}):
        assert client.patch(f"/recipes/{recipe['id']}", json=body).status_code == 422
        assert client.post("/recipes", json={"name": "X", **body}).status_code == 422


def test_an_ordinary_recipe_has_none(client, db_session):
    recipe = make(client)
    assert recipe["shared_source"] is None
    # SQL NULL, not the JSON word.
    assert db_session.query(models.Recipes).filter(models.Recipes.shared_source.is_(None)).count() == 1


def test_a_second_copy_gets_its_own_name(client, site):
    names = [copy(client, "backyard-pale-ale")["name"] for _ in range(3)]
    assert names == ["Backyard Pale Ale", "Backyard Pale Ale (copy)", "Backyard Pale Ale (copy 2)"]


def test_nothing_is_written_when_the_recipe_cannot_be_read(client, site, db_session):
    site.files["recipes/backyard-pale-ale.json"] = b"broken"
    assert client.post("/shared-recipes/backyard-pale-ale/copy").status_code == 502
    assert client.post("/shared-recipes/none/copy").status_code == 404
    assert db_session.query(models.Recipes).count() == 0


def test_the_style_is_the_installed_one(client, site, styles):
    """The same guideline first (another year is the same one), whatever the case."""
    recipe = copy(client, "backyard-pale-ale")
    assert recipe["style_id"] == styles["Brewers Association 2025", "American-style  pale ale"]


def test_the_style_by_its_code_when_the_name_changed(client, site, styles):
    """And never a beer style for a cider, though one has the very name."""
    assert copy(client, "orchard-gate-medium-cider")["style_id"] == styles["BJCP Cider 2025", "Plain Cider"]


def test_no_style_is_guessed(client, site, styles):
    recipe = copy(client, "candle-light-tripel")
    assert recipe["style_id"] is None
    assert recipe["shared_source"]["style"]["name"] == "Belgian-Style Tripel"


# --- share: what will be public ----------------------------------------------


def test_only_the_recipe_is_public(client, site):
    recipe = make(client)
    preview = share(client, recipe["id"], author="Test Brewer", description="A fine ale.", brewed=False)
    assert preview["ready"] is True and preview["problems"] == []
    document = json.loads(preview["text"])
    assert document == preview["document"]
    assert set(document) == {
        "format_version", "slug", "name", "beverage_type", "method", "author", "licence",
        "description", "brewed", "date_added", "tags", "batch_size_l", "boil_time_min",
        "efficiency_percent", "fermentables", "hops", "miscs", "yeasts", "calculated",
    }
    for private in ("Secret", "Karen", "Private tasting", "Corner Shop", "1.23", "LOT9", "cellar", "77"):
        assert private not in preview["text"]
    assert preview["file_name"] == "my-own-ale.json"
    assert preview["has_notes"] is True


def test_the_notes_only_when_ticked_and_never_the_tasting_notes(client, site):
    recipe = make(client)
    text = share(client, recipe["id"], author="T", description="D", include_notes=True)["text"]
    assert "Karen" in text and "cellar" in text
    assert "Private tasting" not in text


def test_the_form_is_filled_in(client, site):
    recipe = make(client, name="Äpple & <3?".replace("<", "less "))
    preview = share(client, recipe["id"], author="Test & Co", description="D")
    parsed = urlparse(preview["submit_url"])
    assert (parsed.scheme, parsed.netloc, parsed.path) == ("https", "github.com", "/hoppybrew/recipes/issues/new")
    query = parse_qs(parsed.query, strict_parsing=True)
    assert set(query) == {"template", "title", "credit", "recipe"}
    assert query["template"] == ["share-recipe.yml"]
    assert query["credit"] == ["Test & Co"]
    assert json.loads(query["recipe"][0]) == preview["document"]


def test_a_recipe_that_does_not_fit_in_an_address(client, site):
    recipe = make(client, notes="Rühre es gut um. " * 230)
    short = share(client, recipe["id"], author="T", description="D")
    assert short["too_long"] is False and len(short["submit_url"]) <= library.MAX_SUBMIT_URL
    long = share(client, recipe["id"], author="T", description="D", include_notes=True)
    assert (long["ready"], long["too_long"], long["submit_url"]) == (True, True, None)
    assert long["form_url"].endswith("template=share-recipe.yml")
    assert json.loads(long["text"])["notes"].startswith("Rühre es")


def test_what_is_missing_is_said_before_anything_can_be_sent(client, site):
    recipe = make(client, yeasts=[], notes=None)
    preview = share(client, recipe["id"], author=" ", description="")
    assert preview["ready"] is False
    assert preview["submit_url"] is None and preview["form_url"] is None
    assert preview["problems"] == [
        "Fill in the name to credit.", "Write a short description.", "The yeast is missing.",
    ]


@pytest.mark.parametrize("changes, words", [
    ({"name": "<b>Ale</b>"}, "without < or >"),
    ({"batch_size": None}, "batch size is missing"),
    ({"fermentables": []}, "fermentables is missing"),
    ({"name": "x" * 90}, "longer than 80"),
    ({"fermentables": [{"name": "Malt", "type": "Grain", "amount": 5}]}, "cannot be worked out"),
])
def test_a_recipe_that_cannot_be_shared_yet_says_why(client, site, changes, words):
    preview = share(client, make(client, **changes)["id"], author="T", description="D")
    assert not preview["ready"]
    assert words in " ".join(preview["problems"])


def test_a_link_is_not_taken(client, site):
    preview = share(client, make(client)["id"], author="T", description="See www.example.org")
    assert "Take the links out: shared recipes are plain text." in preview["problems"]


def test_imported_words_become_the_format_s(client, site):
    recipe = make(
        client, brewer=None,
        fermentables=[{"name": "Malt", "type": "grain", "amount": 4.5359237, "yield_": 80, "color": 2}],
        hops=[
            {"name": "A", "amount": 10, "alpha": 5, "use": "Aroma", "time": 10, "form": "Pellets"},
            {"name": "B", "amount": 10, "use": "Dry Hop", "time": 4320},
            {"name": "C", "amount": 10, "use": "Dry Hop", "time": 3, "display_time": "3 days"},
        ],
        miscs=[
            {"name": "Moss", "type": "fining", "use": "Boil", "amount": 5, "display_amount": "5 g"},
            {"name": "Odd", "type": "Magic", "use": "Kegging", "amount": 1},
        ],
        yeasts=[{"name": "Y", "type": "Hybrid", "attenuation": 0.75, "amount": 1}],
    )
    document = share(client, recipe["id"], author="T", description="D")["document"]
    assert [(h["use"], h.get("time_min"), h.get("days"), h.get("form")) for h in document["hops"]] == [
        ("Whirlpool", 10, None, "Pellet"), ("Dry Hop", None, 3, None), ("Dry Hop", None, 3, None),
    ]
    assert document["miscs"][0]["amount_g"] == 5 and document["miscs"][0]["type"] == "Fining"
    assert (document["miscs"][1]["type"], document["miscs"][1]["use"]) == ("Other", "Bottling")
    assert document["yeasts"][0]["attenuation_percent"] == 75
    assert document["yeasts"][0]["type"] == "Other"


def test_whether_it_was_brewed_starts_from_the_batches(client, site, db_session):
    recipe = make(client)
    assert share(client, recipe["id"])["brewed"] is False
    batch = client.post("/batches", json={
        "recipe_id": recipe["id"], "batch_name": "B", "batch_number": 1, "batch_size": 20,
        "brewer": "Me", "brew_date": "2026-12-22T10:00:00",
    }).json()
    assert share(client, recipe["id"])["brewed"] is False
    db_session.query(models.Batches).filter_by(id=batch["id"]).update({"status": "fermenting"})
    db_session.commit()
    preview = share(client, recipe["id"], author="T", description="D")
    assert (preview["brewed"], preview["document"]["brewed"]) == (True, "yes")
    assert share(client, recipe["id"], author="T", description="D", brewed=False)["document"]["brewed"] == "not yet"

    refused = client.post(f"/recipes/{batch['recipe_id']}/share", json={})
    assert refused.status_code == 409 and "brewed from" in refused.json()["detail"]


# --- share: whose is it? -----------------------------------------------------


def test_somebody_else_s_name_asks_first(client, site):
    recipe = make(client, brewer="Famous Brewer")
    preview = share(client, recipe["id"], author="T", description="D")
    assert preview["written_by"] == "Famous Brewer"
    assert preview["ready"] is False and preview["submit_url"] is None and preview["problems"] == []
    assert share(client, recipe["id"], author="T", description="D", confirmed=True)["submit_url"]


def test_one_s_own_name_does_not():
    user = SimpleNamespace(username="kim", full_name="Kim Brewer")
    assert library._names_of(user) == {"kim", "kim brewer"}


def test_an_unchanged_copy_is_not_shared_again(client, site):
    recipe = copy(client, "warm-scarf-ginger-cider")
    client.patch(f"/recipes/{recipe['id']}", json={"name": "All Mine", "brewer": "Me", "notes": "x"})
    refused = client.post(f"/recipes/{recipe['id']}/share", json={"author": "Me", "description": "D"})
    assert refused.status_code == 409
    assert "copy of \"Warm Scarf Ginger Cider\" by HoppyBrew" in refused.json()["detail"]


def test_a_changed_copy_keeps_the_first_author(client, site):
    recipe = copy(client, "backyard-pale-ale")
    hop = recipe["hops"][0]
    client.put(
        f"/recipes/{recipe['id']}/ingredients/hops/{hop['id']}",
        json={**{k: hop[k] for k in ("name", "alpha", "form", "use", "time")}, "amount": 99},
    )
    # The collection takes a name once, so the version needs its own.
    preview = share(client, recipe["id"], author="Me", description="With more hops.")
    assert preview["ready"] is False and "a name of its own" in preview["problems"][0]
    client.patch(f"/recipes/{recipe['id']}", json={"name": "Backyard Hop Ale"})
    preview = share(client, recipe["id"], author="Me", description="With more hops.")
    assert preview["written_by"] is None and preview["ready"] is True
    assert preview["document"]["slug"] == "backyard-hop-ale"
    assert preview["document"]["author"] == "Me"
    assert preview["document"]["based_on"] == preview["based_on"] == {
        "name": "Backyard Pale Ale", "author": "HoppyBrew", "licence": "CC-BY-4.0",
        "url": PAGES + "#backyard-pale-ale",
    }
    # The mash and the water the copy came with go along.
    assert preview["document"]["mash"]["steps"][0]["temperature_c"] == 66
    # And there is no key in the request to change the credit with.
    assert client.post(f"/recipes/{recipe['id']}/share", json={"based_on": None}).status_code == 422


def test_sharing_needs_a_place_to_share_to(client, site, monkeypatch):
    recipe = make(client)
    monkeypatch.setattr(settings, "SHARED_RECIPES_URL", "https://recipes.example.org/")
    preview = share(client, recipe["id"], author="T", description="D")
    assert (preview["ready"], preview["form_url"], preview["submit_url"], preview["too_long"]) == (
        True, None, None, False)
    monkeypatch.setattr(settings, "SHARED_RECIPES_URL", "")
    assert client.post(f"/recipes/{recipe['id']}/share", json={}).status_code == 409


def test_looking_at_the_preview_asks_nobody(client, site):
    share(client, make(client)["id"], author="T", description="D")
    assert site.requests == []
    assert client.post("/recipes/999/share", json={}).status_code == 404


def test_the_preview_writes_nothing(client, site):
    recipe = make(client)
    before = client.get(f"/recipes/{recipe['id']}").json()
    share(client, recipe["id"], author="T", description="D", include_notes=True)
    assert client.get(f"/recipes/{recipe['id']}").json() == before


def test_the_share_text_is_what_the_repository_takes(client, site):
    """Every rule of the schema, by the patterns this app words differently."""
    schema = json.loads((FIXTURES / "recipe.schema.json").read_text())
    document = share(client, make(client)["id"], author="T", description="D", include_notes=True)["document"]
    for key, value in document.items():
        rule = schema["properties"][key]
        if "pattern" in rule:
            assert re.fullmatch(rule["pattern"], value), key


# --- ratings -----------------------------------------------------------------


def rate(site, slug, average, count, **file):
    entry = next(r for r in site.files["index.json"]["recipes"] if r["slug"] == slug)
    entry["rating"] = {"average": average, "count": count, "newest": "2026-12-23"}
    if file:
        site.files[f"ratings/{slug}.json"] = {"slug": slug, "average": average, "count": count, **file}


def test_ratings_in_the_list_and_on_the_recipe(client, site):
    note = {"by": "ann-b", "score": 5, "date": "2026-12-23", "note": "Bright.\nBrew it."}
    rate(site, "backyard-pale-ale", 4.5, 2, scores=[0, 0, 0, 1, 1], newest="2026-12-23", notes=[note])
    items = {i["slug"]: i for i in client.get("/shared-recipes").json()["items"]}
    assert items["backyard-pale-ale"]["rating"] == {"average": 4.5, "count": 2}
    assert items["candle-light-tripel"]["rating"] is None
    assert client.get("/shared-recipes/backyard-pale-ale").json()["rating"] == {
        "average": 4.5, "count": 2, "scores": [0, 0, 0, 1, 1], "notes": [note],
    }


def test_no_request_for_the_ratings_of_a_recipe_without_any(client, site):
    assert client.get("/shared-recipes/backyard-pale-ale").json()["rating"] is None
    assert not [url for url, _ in site.requests if "/ratings/" in url]


@pytest.mark.parametrize("content", [
    None, b"broken", {"slug": "candle-light-tripel", "scores": [0, 0, 0, 0, 1], "notes": []},
    {"slug": "backyard-pale-ale", "scores": [1], "notes": []},
])
def test_the_page_does_not_fail_over_its_ratings(client, site, content):
    rate(site, "backyard-pale-ale", 5, 1)
    if content is not None:
        site.files["ratings/backyard-pale-ale.json"] = content
    body = client.get("/shared-recipes/backyard-pale-ale")
    assert body.status_code == 200
    assert body.json()["rating"] == {"average": 5, "count": 1, "scores": None, "notes": []}


@pytest.mark.parametrize("rating", [
    "five", {"average": 9, "count": 1}, {"average": 4, "count": 0}, {"average": True, "count": 1}, {"count": 1},
])
def test_an_unreadable_rating_leaves_the_recipe_in_the_list(client, site, rating):
    site.files["index.json"]["recipes"][0]["rating"] = rating
    body = client.get("/shared-recipes").json()
    assert body["total"] == 5
    assert all(item["rating"] is None for item in body["items"])


def test_a_bad_note_is_left_out_and_the_others_stay(client, site):
    good = {"by": "ann", "score": 4, "date": "2026-12-23", "note": "Good"}
    rate(site, "backyard-pale-ale", 4, 4, scores=[0, 0, 0, 4, 0], notes=[
        good, {**good, "note": "<script>"}, {**good, "by": "a b"}, {**good, "note": "x" * 501}, "junk",
    ])
    assert client.get("/shared-recipes/backyard-pale-ale").json()["rating"]["notes"] == [good]


def test_best_rated_weighs_how_many_rated(client, site):
    rate(site, "backyard-pale-ale", 5, 1)
    rate(site, "candle-light-tripel", 4.7, 12)
    rate(site, "meadow-blonde-ale", 1, 5)
    items = client.get("/shared-recipes", params={"sort": "best_rated"}).json()["items"]
    assert [i["slug"] for i in items][:3] == [
        "candle-light-tripel", "backyard-pale-ale", "meadow-blonde-ale"]
    assert [i["rating"] for i in items][3:] == [None, None]


def days_ago(*days):
    today = datetime.now(timezone.utc).date()
    return [(today - timedelta(days=n)).isoformat() for n in days]


def rated_on(site, slug, average, dates):
    rate(site, slug, average, max(1, len(dates)))
    entry = next(r for r in site.files["index.json"]["recipes"] if r["slug"] == slug)
    entry["rating"]["dates"] = dates


def test_trending_is_what_was_rated_lately(client, site):
    rated_on(site, "backyard-pale-ale", 5, days_ago(40, 50, 60, 200))
    rated_on(site, "candle-light-tripel", 3, days_ago(1, 29))
    rated_on(site, "meadow-blonde-ale", 4, days_ago(30, 80, 91))
    body = client.get("/shared-recipes", params={"sort": "trending"}).json()
    assert body["trending"] is True
    assert [i["slug"] for i in body["items"]][:3] == [
        "candle-light-tripel", "meadow-blonde-ale", "backyard-pale-ale"]
    # What a card needs, and no more.
    assert body["items"][0]["rating"] == {"average": 3, "count": 2}


def test_trending_waits_for_three_recipes_and_is_the_newest_until_then(client, site):
    rated_on(site, "backyard-pale-ale", 5, days_ago(1))
    rated_on(site, "candle-light-tripel", 5, days_ago(2))
    rated_on(site, "meadow-blonde-ale", 5, days_ago(91))
    trending = client.get("/shared-recipes", params={"sort": "trending"}).json()
    newest = client.get("/shared-recipes").json()
    assert trending["trending"] is False and newest["trending"] is False
    assert trending["items"] == newest["items"]


@pytest.mark.parametrize("dates", ["soon", None, [3, "2026-13-40", "yesterday", None]])
def test_dates_that_cannot_be_read_leave_the_rating(client, site, dates):
    rated_on(site, "backyard-pale-ale", 5, [])
    site.files["index.json"]["recipes"][0]["rating"] = {"average": 5, "count": 1, "dates": dates}
    items = client.get("/shared-recipes").json()["items"]
    assert {"average": 5, "count": 1} in [i["rating"] for i in items]
