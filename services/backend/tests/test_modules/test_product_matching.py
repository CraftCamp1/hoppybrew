"""Unit tests for the alias-aware product matching module (issue #39)."""

from types import SimpleNamespace

from modules.product_matching import (
    normalize_name,
    score_names,
    score_candidate,
    manufacturer_matches,
    best_match,
)


def test_normalize_strips_accents_units_and_punctuation():
    assert normalize_name("Karamél 150 EBC 1kg") == "karamel 150 ebc"
    assert normalize_name("  Cara-150 (250 g) ") == "cara 150"
    # pure packaging string normalizes to empty
    assert normalize_name("1kg") == ""
    assert normalize_name(None) == ""


def test_score_names_uses_aliases():
    # Supplier uses a distributor alias that doesn't match the canonical name.
    primary = "Caramel Malt 150"
    aliases = ["Slot Karamel 150", "Cara 150"]
    direct = score_names("Slot Karamel 150 EBC", primary)
    aliased = score_names("Slot Karamel 150 EBC", primary, aliases)
    assert aliased > direct
    assert aliased >= 80.0


def test_manufacturer_match_boost():
    base = score_candidate("Pilsner Malt", "Pilsner Malt")
    boosted = score_candidate(
        "Pilsner Malt",
        "Pilsner Malt",
        product_manufacturer="Weyermann",
        candidate_manufacturer="weyermann ",
    )
    assert boosted >= base
    assert boosted <= 100.0


def test_manufacturer_matches_normalizes():
    assert manufacturer_matches("Viking Malt", "viking malt")
    assert not manufacturer_matches("Viking Malt", "Weyermann")
    assert not manufacturer_matches(None, "Weyermann")


def test_best_match_picks_aliased_candidate():
    candidates = [
        SimpleNamespace(id=1, name="Pale Ale Malt", aliases=[], manufacturer=None),
        SimpleNamespace(
            id=2,
            name="Caramel Malt 150",
            aliases=["Slot Karamel 150"],
            manufacturer=None,
        ),
    ]
    match, score = best_match("Slot Karamel 150 EBC", candidates)
    assert match is not None
    assert match.id == 2
    assert score >= 80.0


def test_best_match_empty_candidates():
    match, score = best_match("anything", [])
    assert match is None
    assert score == 0.0
