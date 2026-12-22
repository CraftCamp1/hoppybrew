"""A cider recipe matched against the BJCP 2025 cider and perry styles.

The styles carry OG, FG and ABV ranges, so a cider is matched on all three.
The World Beer Cup's cider styles carry an ABV range of 3 to 10 % and nothing
else (one has no numbers at all); a style that can only be compared on one
figure must not come out ahead of one that fits on three.
"""

import pytest

import Database.Models as models
from Services.style_scrapers.refresh import refresh

WBC_CIDERS = (
    ("Botanical or Spiced Cider", 3, 10),
    ("Fruited Cider", 3, 10),
    ("No/Low-Tannin Cider", 3, 10),
    ("Single Varietal Cider", 3, 10),
    ("Tannic Cider", 3, 10),
    ("Experimental, Barrel-Aged or Specialty Cider", None, None),
)

# OG, FG and the ABV the fermentation makes of them (the app's own formula:
# (OG - FG) * 131.25).
DRY = {"og": 1.050, "fg": 1.000, "abv": 6.56}
FRENCH = {"og": 1.050, "fg": 1.012, "abv": 4.99}
ICE = {"og": 1.150, "fg": 1.060, "abv": 11.81}


@pytest.fixture
def styles(db_session):
    """The 16 BJCP styles, the six World Beer Cup rows as an install that
    imported them holds them, and a beer style that shares a cider's numbers."""
    refresh(db_session, sources=("bjcp_cider",))
    cup = models.StyleGuidelineSource(name="World Beer Cup 2026", abbreviation="WBC", is_active=True)
    db_session.add(cup)
    db_session.flush()
    for name, low, high in WBC_CIDERS:
        db_session.add(
            models.BeerStyle(
                guideline_source_id=cup.id, name=name, subcategory="Cider Styles",
                beverage_type="cider", abv_min=low, abv_max=high, is_custom=False,
            )
        )
    db_session.add(
        models.BeerStyle(
            guideline_source_id=cup.id, name="Golden Ale", beverage_type="beer",
            og_min=1.045, og_max=1.055, fg_min=0.998, fg_max=1.004, abv_min=6, abv_max=7,
            is_custom=False,
        )
    )
    db_session.commit()


def _matches(client, recipe, limit=10):
    response = client.get(
        "/beer-styles/match-detailed",
        params={**recipe, "beverage_type": "cider", "limit": limit},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _top(client, recipe, count=3):
    return [match["style"]["name"] for match in _matches(client, recipe)[:count]]


def test_a_dry_cider(client, styles):
    """Fruit and Spiced Cider share one set of ranges and tie; the plain cider
    is a tenth of a point behind them. The numbers cannot tell the three apart."""
    assert set(_top(client, DRY)) == {"Fruit Cider", "Spiced Cider", "Common Cider"}


def test_a_french_style_cider_stopped_sweet(client, styles):
    assert _top(client, FRENCH) == ["French Cider", "Common Cider", "Heirloom Perry"]


def test_an_ice_cider(client, styles):
    """Fire Cider's ranges hold these numbers nearer their middle than Ice
    Cider's do; both fit, and the perry of the same kind follows."""
    assert _top(client, ICE) == ["Fire Cider", "Ice Cider", "Ice Perry"]


@pytest.mark.parametrize("recipe", [DRY, FRENCH, ICE], ids=["dry", "french", "ice"])
def test_the_best_match_fits_on_all_three_figures(client, styles, recipe):
    best = _matches(client, recipe)[0]
    assert best["all_in_range"] is True
    assert best["coverage_score"] == 100.0
    assert best["rating"] in ("excellent", "good")
    assert {key for key, value in best["parameters"].items() if value["score"] is not None} == {
        "og", "fg", "abv",
    }


@pytest.mark.parametrize("recipe", [DRY, FRENCH, ICE], ids=["dry", "french", "ice"])
def test_a_style_with_an_abv_range_only_never_leads(client, styles, recipe):
    """One figure compared of three: low coverage, and the rating says so."""
    matches = _matches(client, recipe, limit=30)
    cup = {name for name, _, _ in WBC_CIDERS}
    ranked = [match["style"]["name"] for match in matches]
    first_cup = next(index for index, name in enumerate(ranked) if name in cup)
    in_range = [
        index for index, match in enumerate(matches)
        if match["style"]["name"] not in cup and match["all_in_range"]
    ]
    # Every BJCP style the cider fits on OG, FG and ABV is ahead of them all.
    assert in_range and max(in_range) < first_cup
    for match in matches:
        if match["style"]["name"] in cup:
            assert match["rating"] == "low_confidence"
            assert match["coverage_score"] <= 33.4


def test_a_fit_at_the_very_edge_of_all_three_ranges_still_leads_them(client, styles):
    """The narrowest case: Common Cider's lowest OG, highest FG and highest
    ABV, against rows whose one range holds that ABV comfortably."""
    matches = _matches(client, {"og": 1.045, "fg": 1.020, "abv": 8.0}, limit=30)
    by_name = {match["style"]["name"]: match for match in matches}
    assert by_name["Common Cider"]["all_in_range"] is True
    for name, low, _ in WBC_CIDERS:
        if low is not None:
            assert by_name["Common Cider"]["confidence_score"] > by_name[name]["confidence_score"]


def test_a_beer_style_with_the_same_numbers_is_not_offered(client, styles):
    assert "Golden Ale" not in [m["style"]["name"] for m in _matches(client, DRY, limit=50)]
