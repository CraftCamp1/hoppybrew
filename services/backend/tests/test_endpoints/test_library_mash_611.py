"""Ingredient library and mash profile write rules (#611).

Each test is one item of the issue, asked through the routes:

1. ``POST /library/price-history`` with an unknown ``ingredient_type`` is a 422
   and writes nothing (it was a 500 after the price row was committed).
2. ``PUT /library/fermentables/{id}`` with a colour bound sent as ``null``
   clears that bound, EBC and SRM both (it was a 500 from ``ebc_to_srm(None)``).
3. A mash profile needs a name: ``POST /mash`` without one, or ``PUT`` with
   ``null`` or a blank one, is a 422 that says so. A profile stored without a
   name before this rule still reads, and can still be edited and named.
4. ``POST /mash/from-template/{id}`` writes the profile and its steps in one
   transaction, and a name taken behind the pre-check is a 409, as on
   ``POST /mash``.
5. ``GET /library/search?types=hop, fermentable`` searches both types.
"""

import pytest

import Database.Models as models
from Database.Models.Ingredients.ingredient_library import (
    LibraryFermentable,
    PriceHistory,
)
from modules import mash_profile_service


# ---------------------------------------------------------------------------
# 1. Price history: the ingredient type is one of the four
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("bad_type", ["grain", "Hop", "", "hops"])
def test_price_for_an_unknown_ingredient_type_is_422_and_writes_nothing(
    client, db_session, bad_type
):
    resp = client.post(
        "/library/price-history",
        json={"ingredient_type": bad_type, "ingredient_id": 1, "price": 4.5},
    )

    assert resp.status_code == 422, resp.text
    detail = resp.json()["detail"]
    assert detail[0]["loc"][-1] == "ingredient_type"
    assert "fermentable" in detail[0]["msg"] and "misc" in detail[0]["msg"]
    assert db_session.query(PriceHistory).count() == 0


def test_price_for_a_known_type_is_still_recorded(client, db_session):
    fermentable = client.post("/library/fermentables", json={"name": "Pils"}).json()

    resp = client.post(
        "/library/price-history",
        json={
            "ingredient_type": "fermentable",
            "ingredient_id": fermentable["id"],
            "price": 2.25,
            "unit": "per kg",
        },
    )

    assert resp.status_code == 201, resp.text
    assert resp.json()["ingredient_type"] == "fermentable"
    item = client.get(f"/library/fermentables/{fermentable['id']}").json()
    assert item["current_price"] == pytest.approx(2.25)
    assert item["price_per_unit"] == "per kg"


def test_a_stored_price_row_of_an_old_unknown_type_still_reads(client, db_session):
    """The 500 came after the commit, so such rows can exist; reads keep working."""
    db_session.add(PriceHistory(ingredient_type="grain", ingredient_id=1, price=3))
    db_session.commit()

    resp = client.get("/library/price-history")

    assert resp.status_code == 200, resp.text
    assert [r["ingredient_type"] for r in resp.json()] == ["grain"]


# ---------------------------------------------------------------------------
# 2. Clearing a fermentable's colour bound
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("bound", ["min", "max"])
def test_clearing_a_colour_bound_stores_null_for_ebc_and_srm(
    client, db_session, bound
):
    other = "max" if bound == "min" else "min"
    created = client.post(
        "/library/fermentables",
        json={"name": "Crystal", "color_ebc_min": 100, "color_ebc_max": 150},
    ).json()
    assert created[f"color_srm_{bound}"] is not None

    resp = client.put(
        f"/library/fermentables/{created['id']}", json={f"color_ebc_{bound}": None}
    )

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body[f"color_ebc_{bound}"] is None
    assert body[f"color_srm_{bound}"] is None
    # The other bound is untouched.
    assert body[f"color_ebc_{other}"] == created[f"color_ebc_{other}"]
    assert body[f"color_srm_{other}"] == pytest.approx(created[f"color_srm_{other}"])
    row = db_session.get(LibraryFermentable, created["id"])
    assert getattr(row, f"color_ebc_{bound}") is None
    assert getattr(row, f"color_srm_{bound}") is None


def test_clearing_ebc_with_an_srm_sent_keeps_the_srm_as_sent(client):
    created = client.post(
        "/library/fermentables", json={"name": "Amber", "color_ebc_min": 50}
    ).json()

    resp = client.put(
        f"/library/fermentables/{created['id']}",
        json={"color_ebc_min": None, "color_srm_min": 20},
    )

    assert resp.status_code == 200, resp.text
    assert resp.json()["color_ebc_min"] is None
    assert resp.json()["color_srm_min"] == pytest.approx(20)


# ---------------------------------------------------------------------------
# 3. Mash profiles need a name
# ---------------------------------------------------------------------------

NAME_REQUIRED = "A mash profile needs a name."


@pytest.mark.parametrize(
    "body",
    [{"version": 1}, {"name": None}, {"name": ""}, {"name": "   "}],
    ids=["missing", "null", "empty", "blank"],
)
def test_creating_a_mash_profile_without_a_name_is_422(client, db_session, body):
    resp = client.post("/mash", json=body)

    assert resp.status_code == 422, resp.text
    detail = resp.json()["detail"]
    assert [d["loc"][-1] for d in detail] == ["name"]
    assert detail[0]["msg"] == NAME_REQUIRED
    assert db_session.query(models.MashProfiles).count() == 0


def test_a_second_nameless_create_is_not_a_none_conflict(client):
    """It used to answer "Mash profile with name 'None' already exists"."""
    for _ in range(2):
        resp = client.post("/mash", json={"version": 1})
        assert resp.status_code == 422, resp.text
        assert "'None'" not in resp.text


def test_a_mash_profile_name_is_trimmed(client):
    resp = client.post("/mash", json={"name": "  Step Mash  "})

    assert resp.status_code == 201, resp.text
    assert resp.json()["name"] == "Step Mash"


@pytest.mark.parametrize("name", [None, "", "  "], ids=["null", "empty", "blank"])
def test_renaming_a_mash_profile_to_nothing_is_422_and_keeps_the_name(
    client, name
):
    created = client.post("/mash", json={"name": "Keep Me"}).json()

    resp = client.put(f"/mash/{created['id']}", json={"name": name})

    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"][0]["msg"] == NAME_REQUIRED
    assert client.get(f"/mash/{created['id']}").json()["name"] == "Keep Me"


def test_an_update_that_leaves_the_name_out_is_still_allowed(client):
    created = client.post("/mash", json={"name": "Partial"}).json()

    resp = client.put(f"/mash/{created['id']}", json={"ph": 5.3})

    assert resp.status_code == 200, resp.text
    assert (resp.json()["name"], resp.json()["ph"]) == ("Partial", 5.3)


def test_a_mash_profile_stored_without_a_name_still_reads_and_can_be_named(
    client, db_session
):
    """Nameless rows from before the rule: reads work, writes can repair them."""
    db_session.add(models.MashProfiles(name=None, notes="old"))
    db_session.commit()
    old_id = db_session.query(models.MashProfiles).one().id

    listed = client.get("/mash")
    assert listed.status_code == 200, listed.text
    assert [p["name"] for p in listed.json()] == [None]
    assert client.get(f"/mash/{old_id}").status_code == 200

    # An edit that does not touch the name is fine.
    resp = client.put(f"/mash/{old_id}", json={"notes": "still old"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] is None

    resp = client.put(f"/mash/{old_id}", json={"name": "Named at last"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == "Named at last"


def test_the_new_mash_page_body_is_still_accepted(client):
    """What pages/profiles/mash/newMash.vue posts (blankMash() plus a name)."""
    body = {
        "name": "From the form",
        "version": 1,
        "grain_temp": 20,
        "tun_temp": 20,
        "sparge_temp": 76,
        "ph": 5.4,
        "tun_weight": 15,
        "tun_specific_heat": 3,
        "notes": "",
        "display_grain_temp": "20 °C",
        "display_tun_temp": "20 °C",
        "display_sparge_temp": "76 °C",
        "display_tun_weight": "15 lb",
    }

    resp = client.post("/mash", json=body)

    assert resp.status_code == 201, resp.text


# ---------------------------------------------------------------------------
# 4. Create from template: one transaction, 409 on a raced name
# ---------------------------------------------------------------------------


def test_from_template_name_race_is_409_and_writes_nothing(
    client, db_session, monkeypatch
):
    """The pre-check passes, then the unique constraint refuses the insert."""
    db_session.add(models.MashProfiles(name="Raced Name"))
    db_session.commit()
    # Another request takes the name between the pre-check and the insert.
    monkeypatch.setattr(
        mash_profile_service, "_name_taken", lambda *args, **kwargs: False
    )

    resp = client.post("/mash/from-template/step_mash?custom_name=Raced%20Name")

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == "Mash profile with name 'Raced Name' already exists"
    db_session.expire_all()
    assert db_session.query(models.MashProfiles).count() == 1
    assert db_session.query(models.MashStep).count() == 0


def test_from_template_writes_profile_and_steps_in_one_commit(
    client, monkeypatch
):
    commits = []
    real_commit = mash_profile_service.Session.commit

    def counting_commit(self):
        commits.append(True)
        return real_commit(self)

    monkeypatch.setattr(mash_profile_service.Session, "commit", counting_commit)

    resp = client.post("/mash/from-template/single_infusion")
    monkeypatch.undo()

    assert resp.status_code == 201, resp.text
    assert len(commits) == 1
    steps = client.get(f"/mash/{resp.json()['id']}/steps").json()
    assert [s["name"] for s in steps] == ["Saccharification Rest", "Mash Out"]


def test_from_template_with_a_blank_custom_name_uses_the_template_name(client):
    resp = client.post("/mash/from-template/hochkurz?custom_name=%20%20")

    assert resp.status_code == 201, resp.text
    assert resp.json()["name"] == "Hochkurz - Dry/Crisp"


def test_from_template_custom_name_is_trimmed(client):
    resp = client.post("/mash/from-template/hochkurz?custom_name=%20My%20Lager%20")

    assert resp.status_code == 201, resp.text
    assert resp.json()["name"] == "My Lager"


# ---------------------------------------------------------------------------
# 5. Search types with spaces
# ---------------------------------------------------------------------------


def test_search_types_tolerate_spaces_around_commas(client):
    client.post("/library/fermentables", json={"name": "Golden Promise"})
    client.post("/library/hops", json={"name": "Goldings"})
    client.post("/library/miscs", json={"name": "Gold Flakes", "type": "other"})

    resp = client.get("/library/search", params={"q": "gold", "types": "hop, fermentable"})

    assert resp.status_code == 200, resp.text
    found = resp.json()
    assert [f["name"] for f in found["fermentables"]] == ["Golden Promise"]
    assert [h["name"] for h in found["hops"]] == ["Goldings"]
    assert found["miscs"] == []
