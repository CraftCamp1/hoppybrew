"""Tests for per-style recommended water ion ranges (issue #135)."""

from modules.water_style_targets import (
    ION_KEYS,
    WATER_STYLE_TARGETS,
    get_style_target,
    resolve_style_family,
)


# --- resolution ----------------------------------------------------------
def test_resolve_known_style_keywords():
    assert resolve_style_family("American IPA") == "hoppy_pale_ale"
    assert resolve_style_family("Hazy NEIPA") == "juicy_neipa"
    assert resolve_style_family("Czech Pilsner") == "soft_pale_lager"
    assert resolve_style_family("Irish Dry Stout") == "malty_dark"
    assert resolve_style_family("Hefeweizen") == "wheat"


def test_resolve_family_key_directly():
    assert resolve_style_family("balanced_amber") == "balanced_amber"


def test_resolve_unknown_or_empty_returns_none():
    assert resolve_style_family("") is None
    assert resolve_style_family(None) is None
    assert resolve_style_family("Gose Sour Whatever") is None


def test_neipa_beats_generic_ipa():
    # "New England IPA" contains "ipa" but must resolve to the juicy family.
    assert resolve_style_family("New England IPA") == "juicy_neipa"


# --- data shape ----------------------------------------------------------
def test_every_family_covers_all_six_ions_with_min_le_max():
    for family, target in WATER_STYLE_TARGETS.items():
        assert set(target["ions"]) == set(ION_KEYS), family
        for ion, rng in target["ions"].items():
            assert rng["min"] <= rng["max"], f"{family}.{ion}"
        assert target["so4_cl"]["min"] <= target["so4_cl"]["max"]


def test_hoppy_family_is_sulfate_forward():
    hoppy = WATER_STYLE_TARGETS["hoppy_pale_ale"]
    juicy = WATER_STYLE_TARGETS["juicy_neipa"]
    # Hoppy targets a higher SO4:Cl balance than a juicy/malty profile.
    assert hoppy["so4_cl"]["min"] > juicy["so4_cl"]["max"]
    assert hoppy["ions"]["sulfate"]["max"] > juicy["ions"]["sulfate"]["max"]


def test_get_style_target_includes_resolved_family():
    target = get_style_target("West Coast IPA")
    assert target is not None
    assert target["family"] == "hoppy_pale_ale"
    assert target["query"] == "West Coast IPA"
    assert "ions" in target and "so4_cl" in target


# --- endpoint ------------------------------------------------------------
def test_style_targets_catalog_endpoint(client):
    resp = client.get("/water-profiles/style-targets")
    assert resp.status_code == 200
    families = resp.json()["families"]
    assert "hoppy_pale_ale" in families
    assert set(families["hoppy_pale_ale"]["ions"]) == set(ION_KEYS)


def test_style_targets_resolve_endpoint(client):
    resp = client.get("/water-profiles/style-targets", params={"style": "Stout"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["family"] == "malty_dark"


def test_style_targets_unknown_style_404(client):
    resp = client.get(
        "/water-profiles/style-targets", params={"style": "Totally Unknown"}
    )
    assert resp.status_code == 404


def test_style_targets_route_not_shadowed_by_profile_id(client):
    # Must resolve to the catalog route, not be parsed as /water-profiles/{id}.
    resp = client.get("/water-profiles/style-targets")
    assert resp.status_code == 200
    assert "families" in resp.json()
