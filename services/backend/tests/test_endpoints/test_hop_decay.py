"""Tests for hop alpha-acid decay + dose compensation (issue #42)."""

from modules.brewing_calculations import (
    calculate_hop_current_alpha,
    calculate_compensated_hop_dose,
)


# --- decay function ------------------------------------------------------
def test_fresh_hops_keep_full_alpha():
    assert calculate_hop_current_alpha(12.0, 30.0, 0, 20.0) == 12.0


def test_zero_hsi_means_no_decay():
    assert calculate_hop_current_alpha(12.0, 0.0, 365, 20.0) == 12.0


def test_six_months_at_20c_loses_hsi_percent():
    # HSI is defined as % lost over 6 months at 20°C, so a 10% AA at HSI 30
    # should read ~7.0 after 182.5 days.
    aa = calculate_hop_current_alpha(10.0, 30.0, 182.5, 20.0)
    assert 6.9 <= aa <= 7.1


def test_warmer_storage_decays_faster():
    cool = calculate_hop_current_alpha(10.0, 30.0, 182.5, 20.0)
    warm = calculate_hop_current_alpha(10.0, 30.0, 182.5, 35.0)
    assert warm < cool


# --- compensation --------------------------------------------------------
def test_compensation_scales_weight_by_alpha_ratio():
    comp = calculate_compensated_hop_dose(28.0, 12.0, 7.0)
    assert comp["compensation_factor"] == round(12.0 / 7.0, 3)
    assert comp["compensated_weight"] == round(28.0 * 12.0 / 7.0, 2)


# --- endpoint ------------------------------------------------------------
def test_hop_decay_endpoint_basic(client):
    resp = client.post(
        "/calculators/hop-decay",
        json={"original_alpha": 10.0, "hsi_pct": 30.0, "days_stored": 182.5},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert 6.9 <= body["current_alpha"] <= 7.1
    assert 0.6 <= body["decay_factor"] <= 0.75
    assert body["compensated_weight"] is None


def test_hop_decay_endpoint_with_compensation(client):
    resp = client.post(
        "/calculators/hop-decay",
        json={
            "original_alpha": 12.0,
            "hsi_pct": 30.0,
            "days_stored": 182.5,
            "recipe_weight": 28.0,
            "recipe_ref_alpha": 12.0,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    # aged lot is weaker -> need more than the recipe weight.
    assert body["compensated_weight"] > 28.0
    assert body["compensation_factor"] > 1.0


def test_hop_decay_endpoint_validates_alpha(client):
    resp = client.post(
        "/calculators/hop-decay",
        json={"original_alpha": 0, "hsi_pct": 30.0, "days_stored": 100},
    )
    assert resp.status_code == 422


def test_hop_decay_endpoint_refuses_an_impossible_storage_temperature(client):
    """#542: 20,000 C overflowed 2 ** ((T - 20) / 15) into a 500."""
    for temp in (20000.0, 61.0, -31.0):
        resp = client.post(
            "/calculators/hop-decay",
            json={
                "original_alpha": 10.0,
                "hsi_pct": 30.0,
                "days_stored": 100,
                "storage_temp_c": temp,
            },
        )
        assert resp.status_code == 422, temp


def test_hop_decay_endpoint_takes_a_freezer_and_a_hot_loft(client):
    for temp in (-30.0, -18.0, 60.0):
        resp = client.post(
            "/calculators/hop-decay",
            json={
                "original_alpha": 10.0,
                "hsi_pct": 30.0,
                "days_stored": 100,
                "storage_temp_c": temp,
            },
        )
        assert resp.status_code == 200, temp
