"""Import deduplication for mash/fermentation profiles (issue #137).

Imports must reuse an existing value-identical profile instead of creating a
new one — even when the incoming name differs (names are auto-suffixed on
import, so the previous name-based matching never deduplicated).
"""

from modules.brewfather_importer import (
    _get_or_create_mash_profile,
    _get_or_create_fermentation_profile,
)


def _mash(name):
    return {
        "name": name,
        "notes": "",
        "steps": [
            {
                "name": "Saccharification",
                "type": "Infusion",
                "stepTime": 60,
                "stepTemp": 67,
                "rampTime": 0,
                "displayStepTemp": "67 °C",
            }
        ],
    }


def _ferm(name):
    return {
        "name": name,
        "steps": [
            {"type": "Primary", "stepTemp": 19.0, "stepTime": 14, "ramp": 0},
            {"type": "Cold Crash", "stepTemp": 2.0, "stepTime": 2, "ramp": 1},
        ],
    }


def test_identical_mash_reused_despite_different_name(db_session):
    a = _get_or_create_mash_profile(db_session, _mash("Custom"))
    db_session.flush()
    # Same steps, different (auto-suffixed) name -> must reuse the same row.
    b = _get_or_create_mash_profile(db_session, _mash("Custom (2)"))
    assert a.id == b.id


def test_different_mash_creates_new(db_session):
    a = _get_or_create_mash_profile(db_session, _mash("Single infusion"))
    db_session.flush()
    other = _mash("Hotter")
    other["steps"][0]["stepTemp"] = 72  # genuinely different schedule
    b = _get_or_create_mash_profile(db_session, other)
    assert a.id != b.id


def test_identical_fermentation_reused_despite_different_name(db_session):
    a = _get_or_create_fermentation_profile(db_session, _ferm("Ale"))
    db_session.flush()
    b = _get_or_create_fermentation_profile(db_session, _ferm("Ale (44)"))
    assert a.id == b.id


def test_different_fermentation_creates_new(db_session):
    a = _get_or_create_fermentation_profile(db_session, _ferm("Ale"))
    db_session.flush()
    warmer = _ferm("Warmer")
    warmer["steps"][0]["stepTemp"] = 22.0
    b = _get_or_create_fermentation_profile(db_session, warmer)
    assert a.id != b.id
