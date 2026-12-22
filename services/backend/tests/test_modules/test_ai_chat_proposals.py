"""How a proposal is made from what the AI sends (modules/ai_chat/proposals.py)."""

import pytest

import Database.Models as models
from modules import recipe_service
from modules.ai_chat import proposals
from modules.ai_chat.proposals import ProposalRefused
from tests.test_endpoints.test_ai_chat import BEER, CIDER, NEW_BEER, NEW_CIDER, make


def propose(db, **data):
    return proposals.build(db, proposals.parse_input({"reason": "Because.", **data}))


@pytest.fixture
def beer(client, db_session):
    recipe = make(client, {
        **BEER, "taste_notes": "Mine alone", "hops": BEER["hops"] + [
            {"name": "Cascade", "amount": 50, "alpha": 6.0, "use": "Dry Hop", "time": 4320, "form": "Pellet"}],
    })
    return db_session.get(models.Recipes, recipe["id"])


def test_only_what_changes_changes(db_session, beer):
    built = propose(db_session, recipe_id=beer.id, recipe={"notes": "Mash at 68."})
    assert [(c["label"], c["before"], c["after"]) for c in built.summary["changes"]] == [
        ("Notes", "Mash at 66.", "Mash at 68.")]
    assert built.summary["figures"]["before"] == built.summary["figures"]["after"]
    before = recipe_service.fetch_recipe(db_session, beer.id)
    assert built.body["taste_notes"] == "Mine alone" and built.body["brewer"] == "Secret Person"
    assert built.body["est_og"] == before.est_og and built.body["fermentables"][0]["cost_per_unit"] == 1234.5


def test_a_list_replaces_the_list_and_rows_are_recognised(db_session, beer):
    built = propose(db_session, recipe_id=beer.id, recipe={"hops": [
        {"name": "cascade", "amount_g": 100, "alpha_percent": 6, "use": "Dry Hop", "days": 3},
        {"name": "Citra", "amount_g": 20, "alpha_percent": 12, "use": "Whirlpool", "time_min": 20},
    ]})
    kinds = {(c["label"].lower(), c["kind"]) for c in built.summary["changes"]}
    assert kinds == {("cascade", "changed"), ("citra", "added"), ("cascade", "removed")}
    after = built.summary["figures"]
    assert after["after"]["og"] == after["before"]["og"]
    assert after["after"]["ibu"] is not None


def test_a_bigger_batch_keeps_the_figures(db_session, beer):
    db_session.expire_all()
    first = propose(db_session, recipe_id=beer.id, scale_to_batch_size_l=20.0,
                    recipe={"name": "Same"}).summary["figures"]["after"]
    built = propose(db_session, recipe_id=beer.id, scale_to_batch_size_l=40, recipe={})
    figures = built.summary["figures"]["after"]
    assert built.body["batch_size"] == 40 and built.body["fermentables"][0]["amount"] == 9
    assert figures["og"] == pytest.approx(first["og"], abs=0.004)


def test_a_cider_that_stops_sweet(db_session):
    built = propose(db_session, recipe={**NEW_CIDER["recipe"], "planned_fg": 1.012, "co2_volumes": 2.4})
    figures = built.summary["figures"]["after"]
    assert figures["fg"] == 1.012 and figures["abv"] < 5.6 and figures["ibu"] is None
    assert "2.4" in {f["label"]: f["text"] for f in built.summary["facts"]}["Carbonation"]
    dry = propose(db_session, recipe=NEW_CIDER["recipe"]).summary["figures"]["after"]
    assert dry["abv"] > figures["abv"]


def test_a_preservative_is_pointed_out(db_session):
    juice = {**NEW_CIDER["recipe"]["fermentables"][0], "contains_preservatives": True}
    built = propose(db_session, recipe={**NEW_CIDER["recipe"], "fermentables": [juice]})
    assert "preservative" in built.summary["warnings"][0]


def test_a_style_by_its_name(client, db_session):
    source = models.StyleGuidelineSource(name="BJCP 2021", year=2021)
    db_session.add(source)
    db_session.flush()
    style = models.BeerStyle(name="Best Bitter", style_code="11B", guideline_source_id=source.id)
    db_session.add(style)
    db_session.commit()
    built = propose(db_session, recipe={**NEW_BEER["recipe"], "style": "best bitter"})
    assert built.body["style_id"] == style.id
    with pytest.raises(ProposalRefused, match="not installed"):
        propose(db_session, recipe={**NEW_BEER["recipe"], "style": "Moon Ale"})


@pytest.mark.parametrize("data,words", [
    ({"recipe": {"beverage_type": "cider"}}, "cannot be changed"),
    ({"recipe": {}}, "Nothing"),
    ({"recipe": {"batch_size_l": 20}}, "Nothing"),
    ({"recipe": {"fermentables": [{"name": "Malt", "type": "Grain", "amount_l": 4}]}}, "amount_kg"),
    ({"recipe": {"fermentables": [{"name": "Malt", "type": "Grain", "amount_kg": 0}]}}, "cannot work out"),
])
def test_a_change_that_makes_no_sense(db_session, beer, data, words):
    with pytest.raises(ProposalRefused, match=words):
        propose(db_session, recipe_id=beer.id, **data)


def test_the_copy_a_batch_was_brewed_from_is_left_alone(db_session, beer):
    copy = models.Recipes(name="Brewed", is_batch=True, origin_recipe_id=beer.id, batch_size=20)
    db_session.add(copy)
    db_session.commit()
    with pytest.raises(ProposalRefused, match=f"Its recipe is {beer.id}"):
        propose(db_session, recipe_id=copy.id, recipe={"notes": "x"})


def test_the_fingerprint_follows_the_recipe_and_not_the_order_of_its_rows(client, db_session, beer):
    first = proposals.fingerprint(recipe_service.fetch_recipe(db_session, beer.id))
    assert proposals.fingerprint(recipe_service.fetch_recipe(db_session, beer.id)) == first
    beer.hops[0].amount = 41
    db_session.commit()
    db_session.expire_all()
    assert proposals.fingerprint(recipe_service.fetch_recipe(db_session, beer.id)) != first


def test_a_cider_has_no_hops(client, db_session):
    recipe = make(client, CIDER)
    with pytest.raises(ProposalRefused, match="no hops"):
        propose(db_session, recipe_id=recipe["id"], recipe={"hops": NEW_BEER["recipe"]["hops"]})
