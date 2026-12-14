import Database.Models as models


def test_create_style_guideline_source(client, db_session):
    """Test creating a new style guideline source"""
    response = client.post(
        "/style-guideline-sources",
        json={
            "name": "BJCP 2021",
            "year": 2021,
            "abbreviation": "BJCP",
            "description": "BJCP Beer Style Guidelines 2021 Edition",
            "is_active": True,
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "BJCP 2021"
    assert data["year"] == 2021
    assert data["abbreviation"] == "BJCP"
    assert "id" in data


def test_get_all_style_guideline_sources(client, db_session):
    """Test getting all style guideline sources"""
    # Create test sources
    source1 = models.StyleGuidelineSource(
        name="BJCP 2021", year=2021, abbreviation="BJCP", is_active=True
    )
    source2 = models.StyleGuidelineSource(
        name="Brewers Association 2025", year=2025, abbreviation="BA", is_active=True
    )
    db_session.add_all([source1, source2])
    db_session.commit()

    response = client.get("/style-guideline-sources")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert any(s["name"] == "BJCP 2021" for s in data)
    assert any(s["name"] == "Brewers Association 2025" for s in data)


def test_get_style_guideline_source_by_id(client, db_session):
    """Test getting a specific style guideline source"""
    source = models.StyleGuidelineSource(
        name="BJCP 2021", year=2021, abbreviation="BJCP"
    )
    db_session.add(source)
    db_session.commit()
    db_session.refresh(source)

    response = client.get(f"/style-guideline-sources/{source.id}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == source.id
    assert data["name"] == "BJCP 2021"


def test_update_style_guideline_source(client, db_session):
    """Test updating a style guideline source"""
    source = models.StyleGuidelineSource(name="BJCP 2021", year=2021, is_active=True)
    db_session.add(source)
    db_session.commit()
    db_session.refresh(source)

    response = client.put(
        f"/style-guideline-sources/{source.id}", json={"is_active": False}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["is_active"] is False


def test_create_style_category(client, db_session):
    """Test creating a new style category"""
    # First create a guideline source
    source = models.StyleGuidelineSource(name="BJCP 2021", year=2021)
    db_session.add(source)
    db_session.commit()
    db_session.refresh(source)

    response = client.post(
        "/style-categories",
        json={
            "guideline_source_id": source.id,
            "name": "American Ale",
            "code": "18",
            "description": "American-style ales",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "American Ale"
    assert data["code"] == "18"


def test_get_style_categories_by_guideline(client, db_session):
    """Test getting categories filtered by guideline source"""
    source1 = models.StyleGuidelineSource(name="BJCP 2021", year=2021)
    source2 = models.StyleGuidelineSource(name="BA 2025", year=2025)
    db_session.add_all([source1, source2])
    db_session.commit()
    db_session.refresh(source1)
    db_session.refresh(source2)

    cat1 = models.StyleCategory(
        guideline_source_id=source1.id, name="American Ale", code="18"
    )
    cat2 = models.StyleCategory(
        guideline_source_id=source2.id, name="American IPA", code="21"
    )
    db_session.add_all([cat1, cat2])
    db_session.commit()

    response = client.get(f"/style-categories?guideline_source_id={source1.id}")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["name"] == "American Ale"


def test_create_beer_style(client, db_session):
    """Test creating a new beer style"""
    source = models.StyleGuidelineSource(name="BJCP 2021", year=2021)
    db_session.add(source)
    db_session.commit()
    db_session.refresh(source)

    category = models.StyleCategory(
        guideline_source_id=source.id, name="IPA", code="21"
    )
    db_session.add(category)
    db_session.commit()
    db_session.refresh(category)

    response = client.post(
        "/beer-styles",
        json={
            "guideline_source_id": source.id,
            "category_id": category.id,
            "name": "American IPA",
            "style_code": "21A",
            "subcategory": "American IPA",
            "abv_min": 5.5,
            "abv_max": 7.5,
            "og_min": 1.056,
            "og_max": 1.070,
            "fg_min": 1.008,
            "fg_max": 1.014,
            "ibu_min": 40,
            "ibu_max": 70,
            "color_min_srm": 6,
            "color_max_srm": 14,
            "description": "A decidedly hoppy and bitter, moderately strong American pale ale",
            "is_custom": False,
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "American IPA"
    assert data["style_code"] == "21A"
    assert data["is_custom"] is True  # Should be forced to True
    assert data["abv_min"] == 5.5
    assert data["ibu_min"] == 40


def test_get_all_beer_styles(client, db_session):
    """Test getting all beer styles"""
    source = models.StyleGuidelineSource(name="BJCP 2021", year=2021)
    db_session.add(source)
    db_session.commit()
    db_session.refresh(source)

    style1 = models.BeerStyle(
        guideline_source_id=source.id,
        name="American IPA",
        style_code="21A",
        is_custom=False,
    )
    style2 = models.BeerStyle(
        guideline_source_id=source.id,
        name="American Pale Ale",
        style_code="18B",
        is_custom=False,
    )
    db_session.add_all([style1, style2])
    db_session.commit()

    response = client.get("/beer-styles")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2


def test_get_beer_style_by_id(client, db_session):
    """Test getting a specific beer style"""
    source = models.StyleGuidelineSource(name="BJCP 2021", year=2021)
    db_session.add(source)
    db_session.commit()
    db_session.refresh(source)

    style = models.BeerStyle(
        guideline_source_id=source.id,
        name="American IPA",
        style_code="21A",
        abv_min=5.5,
        abv_max=7.5,
        is_custom=False,
    )
    db_session.add(style)
    db_session.commit()
    db_session.refresh(style)

    response = client.get(f"/beer-styles/{style.id}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == style.id
    assert data["name"] == "American IPA"
    assert data["abv_min"] == 5.5


def test_search_beer_styles_by_name(client, db_session):
    """Test searching beer styles by name"""
    source = models.StyleGuidelineSource(name="BJCP 2021", year=2021)
    db_session.add(source)
    db_session.commit()
    db_session.refresh(source)

    style1 = models.BeerStyle(
        guideline_source_id=source.id, name="American IPA", is_custom=False
    )
    style2 = models.BeerStyle(
        guideline_source_id=source.id, name="American Pale Ale", is_custom=False
    )
    style3 = models.BeerStyle(
        guideline_source_id=source.id, name="English IPA", is_custom=False
    )
    db_session.add_all([style1, style2, style3])
    db_session.commit()

    response = client.get("/beer-styles/search?query=IPA")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert all("IPA" in s["name"] for s in data)


def test_search_beer_styles_by_abv_range(client, db_session):
    """Test searching beer styles by ABV range"""
    source = models.StyleGuidelineSource(name="BJCP 2021", year=2021)
    db_session.add(source)
    db_session.commit()
    db_session.refresh(source)

    style1 = models.BeerStyle(
        guideline_source_id=source.id,
        name="Light Lager",
        abv_min=4.0,
        abv_max=5.0,
        is_custom=False,
    )
    style2 = models.BeerStyle(
        guideline_source_id=source.id,
        name="American IPA",
        abv_min=5.5,
        abv_max=7.5,
        is_custom=False,
    )
    style3 = models.BeerStyle(
        guideline_source_id=source.id,
        name="Imperial Stout",
        abv_min=8.0,
        abv_max=12.0,
        is_custom=False,
    )
    db_session.add_all([style1, style2, style3])
    db_session.commit()

    # Search for styles that can produce 6% ABV beer
    response = client.get("/beer-styles/search?abv_min=6.0&abv_max=6.0")
    assert response.status_code == 200
    data = response.json()
    # Should match American IPA (5.5-7.5%) but not Light Lager or Imperial Stout
    assert len(data) == 1
    assert data[0]["name"] == "American IPA"


def test_search_beer_styles_by_ibu_range(client, db_session):
    """Test searching beer styles by IBU range"""
    source = models.StyleGuidelineSource(name="BJCP 2021", year=2021)
    db_session.add(source)
    db_session.commit()
    db_session.refresh(source)

    style1 = models.BeerStyle(
        guideline_source_id=source.id,
        name="Light Lager",
        ibu_min=8,
        ibu_max=15,
        is_custom=False,
    )
    style2 = models.BeerStyle(
        guideline_source_id=source.id,
        name="American IPA",
        ibu_min=40,
        ibu_max=70,
        is_custom=False,
    )
    db_session.add_all([style1, style2])
    db_session.commit()

    response = client.get("/beer-styles/search?ibu_min=50&ibu_max=60")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["name"] == "American IPA"


def test_update_custom_beer_style(client, db_session):
    """Test updating a custom beer style"""
    source = models.StyleGuidelineSource(name="BJCP 2021", year=2021)
    db_session.add(source)
    db_session.commit()
    db_session.refresh(source)

    style = models.BeerStyle(
        guideline_source_id=source.id, name="My Custom IPA", is_custom=True
    )
    db_session.add(style)
    db_session.commit()
    db_session.refresh(style)

    response = client.put(
        f"/beer-styles/{style.id}", json={"description": "My special custom IPA recipe"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["description"] == "My special custom IPA recipe"


def test_cannot_update_standard_style(client, db_session):
    """Test that standard styles cannot be updated"""
    source = models.StyleGuidelineSource(name="BJCP 2021", year=2021)
    db_session.add(source)
    db_session.commit()
    db_session.refresh(source)

    style = models.BeerStyle(
        guideline_source_id=source.id, name="American IPA", is_custom=False
    )
    db_session.add(style)
    db_session.commit()
    db_session.refresh(style)

    response = client.put(
        f"/beer-styles/{style.id}", json={"description": "Modified description"}
    )
    assert response.status_code == 403
    assert "Cannot modify standard beer styles" in response.json()["detail"]


def test_delete_custom_beer_style(client, db_session):
    """Test deleting a custom beer style"""
    source = models.StyleGuidelineSource(name="BJCP 2021", year=2021)
    db_session.add(source)
    db_session.commit()
    db_session.refresh(source)

    style = models.BeerStyle(
        guideline_source_id=source.id, name="My Custom Style", is_custom=True
    )
    db_session.add(style)
    db_session.commit()
    db_session.refresh(style)

    response = client.delete(f"/beer-styles/{style.id}")
    assert response.status_code == 204
    assert response.content == b""


def test_cannot_delete_standard_style(client, db_session):
    """Test that standard styles cannot be deleted"""
    source = models.StyleGuidelineSource(name="BJCP 2021", year=2021)
    db_session.add(source)
    db_session.commit()
    db_session.refresh(source)

    style = models.BeerStyle(
        guideline_source_id=source.id, name="American IPA", is_custom=False
    )
    db_session.add(style)
    db_session.commit()
    db_session.refresh(style)

    response = client.delete(f"/beer-styles/{style.id}")
    assert response.status_code == 403
    assert "Cannot delete standard beer styles" in response.json()["detail"]


def test_filter_beer_styles_by_custom(client, db_session):
    """Test filtering beer styles by custom flag"""
    source = models.StyleGuidelineSource(name="BJCP 2021", year=2021)
    db_session.add(source)
    db_session.commit()
    db_session.refresh(source)

    style1 = models.BeerStyle(
        guideline_source_id=source.id, name="American IPA", is_custom=False
    )
    style2 = models.BeerStyle(
        guideline_source_id=source.id, name="My Custom IPA", is_custom=True
    )
    db_session.add_all([style1, style2])
    db_session.commit()

    # Get only custom styles
    response = client.get("/beer-styles?is_custom=true")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["name"] == "My Custom IPA"

    # Get only standard styles
    response = client.get("/beer-styles?is_custom=false")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["name"] == "American IPA"


# --- match-detailed: centrality scoring + declared-style prior ---------------

def _ipa_and_berliner(db_session):
    """A well-fitting IPA and a poorly-fitting Berliner Weisse for an IPA recipe."""
    source = models.StyleGuidelineSource(name="BJCP 2021", year=2021)
    db_session.add(source)
    db_session.commit()
    db_session.refresh(source)

    ipa = models.BeerStyle(
        guideline_source_id=source.id, name="American IPA", style_code="21A",
        og_min=1.056, og_max=1.070, fg_min=1.008, fg_max=1.014,
        abv_min=5.5, abv_max=7.5, ibu_min=40, ibu_max=70,
        color_min_srm=6, color_max_srm=14, is_custom=False,
    )
    berliner = models.BeerStyle(
        guideline_source_id=source.id, name="Berliner Weisse", style_code="23A",
        og_min=1.028, og_max=1.032, fg_min=1.003, fg_max=1.006,
        abv_min=2.8, abv_max=3.8, ibu_min=3, ibu_max=8,
        color_min_srm=2, color_max_srm=3, is_custom=False,
    )
    db_session.add_all([ipa, berliner])
    db_session.commit()
    db_session.refresh(ipa)
    db_session.refresh(berliner)
    return ipa, berliner


def test_match_detailed_does_not_flat_100_for_broad_fit(client, db_session):
    """Centrality scoring: an in-range beer that isn't dead-centre no longer
    reads a flat 100% overall (the old binary-membership bug)."""
    _ipa_and_berliner(db_session)
    # IPA recipe, in-range for American IPA but off the exact centre of every band.
    resp = client.get(
        "/beer-styles/match-detailed",
        params={"og": 1.058, "fg": 1.013, "abv": 5.8, "ibu": 45, "srm": 7},
    )
    assert resp.status_code == 200
    ipa = next(r for r in resp.json() if r["style"]["name"] == "American IPA")
    assert ipa["parameters"]["og"]["in_range"] is True
    assert ipa["overall_match"] < 100.0  # differentiated, not a flat perfect match


def test_match_detailed_surfaces_weak_declared_style(client, db_session):
    """The recipe's declared style is always returned and flagged, even when its
    vitals rank it below the limit."""
    _ipa, berliner = _ipa_and_berliner(db_session)
    resp = client.get(
        "/beer-styles/match-detailed",
        params={
            "og": 1.062, "abv": 6.5, "ibu": 60, "srm": 8,
            "limit": 1, "declared_style_id": berliner.id,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    # limit=1 would return only the IPA; the weak declared Berliner is appended.
    declared = [r for r in data if r["is_declared"]]
    assert len(declared) == 1
    assert declared[0]["style"]["id"] == berliner.id
    # The strong match is present and NOT flagged as declared.
    assert any(r["style"]["name"] == "American IPA" and not r["is_declared"] for r in data)


def test_match_detailed_no_declared_flag_without_param(client, db_session):
    """Without declared_style_id nothing is flagged is_declared."""
    _ipa_and_berliner(db_session)
    resp = client.get(
        "/beer-styles/match-detailed",
        params={"og": 1.062, "abv": 6.5, "ibu": 60, "srm": 8},
    )
    assert resp.status_code == 200
    assert all(r["is_declared"] is False for r in resp.json())


def _amber_and_flanders(db_session):
    """Two numeric twins: a clean American Amber and a sour Flanders Red that
    share overlapping vitals and differ only in character."""
    source = models.StyleGuidelineSource(name="BJCP 2021", year=2021)
    db_session.add(source)
    db_session.commit()
    db_session.refresh(source)

    common = dict(
        og_min=1.048, og_max=1.057, fg_min=1.008, fg_max=1.014,
        abv_min=4.6, abv_max=6.2, ibu_min=15, ibu_max=25,
        color_min_srm=10, color_max_srm=16, is_custom=False,
        guideline_source_id=source.id,
    )
    amber = models.BeerStyle(
        name="American Amber Ale", style_code="19A",
        ingredients="Neutral pale ale malt. Medium to dark crystal malts. "
        "American hops. Neutral yeast.",
        **common,
    )
    flanders = models.BeerStyle(
        name="Flanders Red Ale", style_code="23B",
        ingredients="Vienna or Munich malts, caramel malts. Sacch, Lacto, and "
        "Brett. Aged in oak.",
        **common,
    )
    db_session.add_all([amber, flanders])
    db_session.commit()
    db_session.refresh(amber)
    db_session.refresh(flanders)
    return amber, flanders


def test_character_signal_demotes_contradicting_style(client, db_session):
    """A sour recipe should rank the sour Flanders above the clean Amber even
    though their vitals are identical."""
    amber, flanders = _amber_and_flanders(db_session)
    vitals = {"og": 1.052, "fg": 1.012, "abv": 5.2, "ibu": 20, "srm": 13}

    # Without character: the twins are near-tied on vitals alone.
    base = {r["style"]["name"]: r["confidence_score"]
            for r in client.get("/beer-styles/match-detailed", params=vitals).json()}

    # With a sour signal: Flanders is nudged up, Amber demoted below it.
    resp = client.get(
        "/beer-styles/match-detailed",
        params={**vitals, "character_signals": "sour"},
    )
    assert resp.status_code == 200
    scored = {r["style"]["name"]: r for r in resp.json()}
    assert scored["Flanders Red Ale"]["confidence_score"] > scored["American Amber Ale"]["confidence_score"]
    # Amber is strictly demoted vs its vitals-only score; Flanders isn't.
    assert scored["American Amber Ale"]["confidence_score"] < base["American Amber Ale"]
    assert "sour" in scored["Flanders Red Ale"]["character"]["style"]
    assert scored["American Amber Ale"]["character"]["reasons"]  # explains the demotion


def test_character_signal_ignored_when_absent(client, db_session):
    """No character param → no adjustment and empty character block."""
    _amber_and_flanders(db_session)
    resp = client.get(
        "/beer-styles/match-detailed",
        params={"og": 1.052, "fg": 1.012, "abv": 5.2, "ibu": 20, "srm": 13},
    )
    assert resp.status_code == 200
    for r in resp.json():
        assert r["character"]["recipe"] == []
        assert r["character"]["delta"] == 0.0
