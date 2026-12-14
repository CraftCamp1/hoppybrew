"""Tests for the style-match confidence model (issue #47)."""

from api.endpoints.beer_styles import (
    _param_specificity,
    _confidence_and_rating,
)


# --- specificity ---------------------------------------------------------
def test_narrow_range_is_specific():
    # og typical width is 0.020; a 0.004-wide range is quite specific.
    assert _param_specificity(1.048, 1.052, 0.020) > 70


def test_broad_range_is_unspecific():
    # abv typical width 4.0; a 0-12 range trivially contains anything -> 0.
    assert _param_specificity(0, 12, 4.0) == 0.0


def test_specificity_none_when_range_absent():
    assert _param_specificity(None, 5, 4.0) is None


# --- confidence + rating -------------------------------------------------
def test_few_parameters_is_low_confidence():
    # Fewer than 3 compared params -> low_confidence even at a perfect raw match.
    _, rating = _confidence_and_rating(100.0, 100.0, 100.0, compared_count=2)
    assert rating == "low_confidence"


def test_low_coverage_caps_rating():
    # High raw match but <60% coverage must not read as good/excellent.
    conf, rating = _confidence_and_rating(95.0, 40.0, 90.0, compared_count=3)
    assert rating == "fair"


def test_strong_full_match_is_excellent():
    conf, rating = _confidence_and_rating(95.0, 100.0, 90.0, compared_count=5)
    assert rating == "excellent"
    assert conf >= 85


def test_specificity_lowers_confidence():
    # Same match + coverage; a broader (less specific) style scores lower.
    high_spec, _ = _confidence_and_rating(90.0, 100.0, 90.0, compared_count=5)
    low_spec, _ = _confidence_and_rating(90.0, 100.0, 10.0, compared_count=5)
    assert low_spec < high_spec
