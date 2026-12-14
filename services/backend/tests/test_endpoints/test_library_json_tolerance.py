"""Regression: malformed JSON list fields must not 500 the library catalog (#66)."""


def test_library_miscs_tolerates_malformed_json(client, db_session):
    from Database.Models import LibraryMisc
    db_session.add_all([
        LibraryMisc(name="Bad Aliases Str", aliases="potassium metabisulfite",
                    price_currency="EUR", is_active=True),
        LibraryMisc(name="Bad Sizes Dict", available_sizes={"100g": 3.5},
                    price_currency="EUR", is_active=True),
        LibraryMisc(name="Good", aliases=["a", "b"], available_sizes=[{"size": "1kg"}],
                    price_currency="EUR", is_active=True),
    ])
    db_session.commit()
    r = client.get("/library/miscs?active_only=false&limit=50")
    assert r.status_code == 200, r.text[:300]
    rows = {m["name"]: m for m in r.json()}
    # bare string coerced to a one-element list; dict coerced to a one-element list
    assert rows["Bad Aliases Str"]["aliases"] == ["potassium metabisulfite"]
    assert rows["Bad Sizes Dict"]["available_sizes"] == [{"100g": 3.5}]
    assert rows["Good"]["aliases"] == ["a", "b"]


def test_library_hops_tolerates_malformed_flavor_profile(client, db_session):
    from Database.Models import LibraryHop
    db_session.add(LibraryHop(name="Bad Flavor", flavor_profile="citrus", is_active=True))
    db_session.commit()
    r = client.get("/library/hops?active_only=false&limit=50")
    assert r.status_code == 200, r.text[:300]
    assert any(h["flavor_profile"] == ["citrus"] for h in r.json())
