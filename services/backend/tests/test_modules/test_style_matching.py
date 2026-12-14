"""Unit tests for the beer-style matching service (issue #4)."""

from types import SimpleNamespace

from modules.style_matching import (
    distance_to_range,
    score_style,
    calculate_match_percentage,
    calculate_centrality_score,
    param_specificity,
    confidence_and_rating,
    rating_for_confidence,
    detect_style_character,
    character_adjustment,
    classify_fermentation_family,
    family_adjustment,
    STYLE_PARAM_TYPICAL_WIDTH,
)


def _style(**kw):
    base = dict(
        abv_min=None, abv_max=None, ibu_min=None, ibu_max=None,
        og_min=None, og_max=None, fg_min=None, fg_max=None,
        color_min_srm=None, color_max_srm=None,
        color_min_ebc=None, color_max_ebc=None,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def test_distance_to_range():
    assert distance_to_range(5.0, 4.0, 6.0) == 0.0   # in range
    assert distance_to_range(3.0, 4.0, 6.0) == 1.0   # below
    assert distance_to_range(8.0, 4.0, 6.0) == 2.0   # above
    assert distance_to_range(None, 4.0, 6.0) is None


def test_score_style_sums_distances_and_reports_matched():
    style = _style(abv_min=4.0, abv_max=6.0, ibu_min=20, ibu_max=40)
    score, matched = score_style(style, abv=5.0, ibu=50)
    assert "abv" in matched and "ibu" in matched
    assert score == 0.0 + 10.0  # abv in-range (0) + ibu 10 over


def test_score_style_infinite_when_nothing_comparable():
    score, matched = score_style(_style(), abv=5.0)
    assert score == float("inf")
    assert matched == []


def test_calculate_match_percentage():
    assert calculate_match_percentage(5.0, 4.0, 6.0) == (100.0, True, 0.0)
    pct, in_range, dev = calculate_match_percentage(3.0, 4.0, 6.0)
    assert in_range is False and pct < 100.0 and dev != 0.0
    assert calculate_match_percentage(None, 4.0, 6.0) == (None, None, None)


def test_centrality_center_is_perfect():
    score, in_range, dev = calculate_centrality_score(5.0, 4.0, 6.0)
    assert score == 100.0 and in_range is True and dev == 0.0


def test_centrality_edge_equals_edge_score():
    # At the range boundary, |z| = 1 -> score == edge_score * 100 (default 82).
    score, in_range, _ = calculate_centrality_score(6.0, 4.0, 6.0)
    assert in_range is True and score == 82.0


def test_centrality_decreases_from_center_to_edge():
    center, _, _ = calculate_centrality_score(5.0, 4.0, 6.0)
    off, _, _ = calculate_centrality_score(5.5, 4.0, 6.0)
    edge, _, _ = calculate_centrality_score(6.0, 4.0, 6.0)
    assert center > off > edge  # strictly rewards centrality


def test_centrality_outside_range_flags_and_penalizes():
    score, in_range, dev = calculate_centrality_score(8.0, 4.0, 6.0)
    assert in_range is False and score < 80.0 and dev != 0.0


def test_centrality_none_inputs():
    assert calculate_centrality_score(None, 4.0, 6.0) == (None, None, None)
    assert calculate_centrality_score(5.0, None, 6.0) == (None, None, None)


def test_centrality_breaks_the_100_percent_tie():
    """The core fix: a value that merely *fits* two different styles should not
    read 100% against both. Only a dead-centre value earns 100."""
    # Beer OG 1.052 sits inside both ranges but is central to neither identically.
    a, _, _ = calculate_centrality_score(1.052, 1.048, 1.057)  # off-centre
    b, _, _ = calculate_centrality_score(1.052, 1.045, 1.060)  # nearer centre
    assert a < 100.0 and b < 100.0  # neither is a flat perfect match
    assert a != b                   # and they are differentiated


def test_param_specificity_narrow_beats_wide():
    narrow = param_specificity(5.0, 5.5, STYLE_PARAM_TYPICAL_WIDTH["abv"])
    wide = param_specificity(2.0, 10.0, STYLE_PARAM_TYPICAL_WIDTH["abv"])
    assert narrow > wide
    assert param_specificity(None, 5.0, 4.0) is None


def test_detect_style_character_from_ingredients():
    assert detect_style_character("Flanders Red Ale. Sacch, Lacto, and Brett.") == {"sour"}
    assert detect_style_character("Irish Stout. Roasted barley.") == {"roast"}
    assert detect_style_character("Rauchbier. Beechwood-smoked malt.") == {"smoke"}
    assert detect_style_character("American Amber Ale. Crystal malts, US hops.") == set()


def test_detect_style_character_ignores_lactose_false_positive():
    # Milk/Sweet Stout lists 'lactose' but is not a sour beer.
    assert "sour" not in detect_style_character("Sweet Stout. Pale malt, lactose.")


def test_detect_style_character_empty_text():
    assert detect_style_character("") == set()
    assert detect_style_character(None) == set()


def test_character_adjustment_agreement_and_contradiction():
    # Match nudges up.
    delta, reasons = character_adjustment({"sour"}, {"sour"})
    assert delta > 0 and any("matches" in r for r in reasons)
    # Beer has the trait, style doesn't -> strong demote.
    demote, reasons = character_adjustment({"sour"}, set())
    assert demote < 0 and any("not typical" in r for r in reasons)
    # Style needs the trait, beer lacks it -> milder demote.
    lack, _ = character_adjustment(set(), {"sour"})
    assert lack < 0 and lack > demote  # recipe-only penalty is the harshest
    # Nothing to compare -> no change.
    assert character_adjustment(set(), set()) == (0.0, [])


def test_rating_for_confidence_thresholds_and_guards():
    assert rating_for_confidence(90, 100, 5) == "excellent"
    assert rating_for_confidence(75, 100, 5) == "good"
    assert rating_for_confidence(55, 100, 5) == "fair"
    # Too few params -> low_confidence regardless of score.
    assert rating_for_confidence(95, 100, 2) == "low_confidence"
    # Weak coverage can't be excellent/good.
    assert rating_for_confidence(90, 40, 5) == "fair"


def test_confidence_and_rating_guards_low_coverage_and_few_params():
    # Too few parameters compared -> capped to low_confidence regardless.
    conf, rating = confidence_and_rating(100, 100, 100, compared_count=2)
    assert rating == "low_confidence"
    # Strong match but weak coverage can't be excellent/good.
    conf, rating = confidence_and_rating(95, 40, 80, compared_count=5)
    assert rating == "fair"
    # Strong all around -> excellent.
    conf, rating = confidence_and_rating(95, 90, 90, compared_count=5)
    assert rating == "excellent"


# ── Ale vs lager classification (the deepest split vitals can't see) ─────────

def test_classify_fermentation_family_basic():
    assert classify_fermentation_family("American IPA") == "ale"
    assert classify_fermentation_family("American-Style India Pale Ale") == "ale"
    assert classify_fermentation_family("American-Style India Pale Lager") == "lager"
    assert classify_fermentation_family("German Pilsner") == "lager"
    assert classify_fermentation_family("Munich Helles") == "lager"
    assert classify_fermentation_family("Doppelbock") == "lager"
    assert classify_fermentation_family("Vienna Lager") == "lager"
    assert classify_fermentation_family("Russian Imperial Stout") == "ale"
    assert classify_fermentation_family("Saison") == "ale"


def test_classify_fermentation_family_tricky_names():
    # Baltic Porter is a LAGER despite "porter" — lager keywords win.
    assert classify_fermentation_family("Baltic Porter") == "lager"
    # Robust Porter is an ale.
    assert classify_fermentation_family("Robust Porter") == "ale"
    # Wheat ales contain lager keywords (dunkel/bock) but are top-fermented ales.
    assert classify_fermentation_family("Dunkelweizen") == "ale"
    assert classify_fermentation_family("Weizenbock") == "ale"
    assert classify_fermentation_family("Berliner Weisse") == "ale"
    # Hybrids that use ale yeast.
    assert classify_fermentation_family("Kölsch") == "ale"
    assert classify_fermentation_family("Altbier") == "ale"


def test_classify_fermentation_family_unknown_is_none():
    assert classify_fermentation_family("") is None
    assert classify_fermentation_family(None) is None
    # A name with no recognizable family keyword makes no judgement.
    assert classify_fermentation_family("Roggenbier") is None


def test_family_adjustment_penalizes_cross_family():
    delta, reasons = family_adjustment("ale", "lager")
    assert delta < 0
    assert reasons and "lager" in reasons[0] and "ale" in reasons[0]


def test_family_adjustment_same_family_no_penalty():
    assert family_adjustment("ale", "ale") == (0.0, [])
    assert family_adjustment("lager", "lager") == (0.0, [])


def test_family_adjustment_unknown_no_penalty():
    # If either family is unknown, make no judgement.
    assert family_adjustment("ale", None) == (0.0, [])
    assert family_adjustment(None, "lager") == (0.0, [])
    assert family_adjustment(None, None) == (0.0, [])
