"""
Tests for hop schedule optimizer endpoints.

T12 moved these to grams and litres (#401): ``batch_size_gal`` ->
``batch_size_l`` and each addition's ``amount_oz`` -> ``amount_g``.
"""

import pytest
from pydantic import ValidationError

from modules.brewing_calculations import tinseth_utilization
from api.endpoints.calculators import (
    calculate_hop_schedule,
    get_hop_substitutions,
    HopScheduleRequest,
    HopSubstitutionRequest,
    HopAddition,
)


def test_calculate_hop_schedule():
    """Test hop schedule calculation with multiple additions."""
    request = HopScheduleRequest(
        hops=[
            HopAddition(
                name="Magnum",
                alpha_acid=12.0,
                amount_g=28.0,
                time_min=60.0,
                type="Bittering",
                form="Pellet",
            ),
            HopAddition(
                name="Cascade",
                alpha_acid=5.5,
                amount_g=28.0,
                time_min=15.0,
                type="Aroma",
                form="Pellet",
            ),
        ],
        batch_size_l=20.0,
        boil_gravity=1.050,
    )

    result = calculate_hop_schedule(request)

    assert result.total_ibu > 0
    assert len(result.hop_contributions) == 2

    # First hop (Magnum) should have higher IBU contribution
    magnum = result.hop_contributions[0]
    assert magnum.name == "Magnum"
    assert magnum.ibu > 30  # Expected ~38-39 IBU
    assert magnum.utilization > 20  # Expected ~23%

    # Second hop (Cascade) should have lower IBU contribution
    cascade = result.hop_contributions[1]
    assert cascade.name == "Cascade"
    assert cascade.ibu > 5  # Expected ~8-9 IBU
    assert cascade.utilization > 10  # Expected ~11%

    # Total should be sum of contributions
    assert abs(result.total_ibu - (magnum.ibu + cascade.ibu)) < 0.1


def test_calculate_hop_schedule_zero_time():
    """Test hop schedule with zero boil time (flameout addition)."""
    request = HopScheduleRequest(
        hops=[
            HopAddition(
                name="Citra",
                alpha_acid=12.0,
                amount_g=57.0,
                time_min=0.0,
                type="Aroma",
                form="Pellet",
            ),
        ],
        batch_size_l=20.0,
        boil_gravity=1.050,
    )

    result = calculate_hop_schedule(request)

    # Flameout additions should have minimal IBU contribution
    assert result.total_ibu == 0.0
    assert result.hop_contributions[0].ibu == 0.0
    assert result.hop_contributions[0].utilization == 0.0


def test_get_hop_substitutions_cascade():
    """Test hop substitution suggestions for Cascade.

    Without an alpha acid the order is by similarity; with one, the closest
    alpha range comes first (#542, held in test_calculator_service.py).
    """
    request = HopSubstitutionRequest(hop_name="Cascade")

    result = get_hop_substitutions(request)

    assert result.original_hop == "Cascade"
    assert len(result.substitutes) > 0

    # Check that substitutes are sorted by similarity score
    for i in range(len(result.substitutes) - 1):
        assert (
            result.substitutes[i].similarity_score
            >= result.substitutes[i + 1].similarity_score
        )

    # Centennial should be a top substitute for Cascade
    sub_names = [sub.name for sub in result.substitutes]
    assert "Centennial" in sub_names


def test_get_hop_substitutions_passes_the_alpha_acid_on():
    """#542: the router used to drop ``alpha_acid`` on the floor."""
    result = get_hop_substitutions(
        HopSubstitutionRequest(hop_name="Cascade", alpha_acid=5.5)
    )
    assert result.substitutes[0].name == "Amarillo"


def test_hop_substitutions_refuse_an_impossible_alpha_acid(client):
    response = client.post(
        "/calculators/hop-substitutions",
        json={"hop_name": "Cascade", "alpha_acid": 150},
    )
    assert response.status_code == 422


def test_get_hop_substitutions_unknown_hop():
    """Test hop substitution for unknown hop variety."""
    request = HopSubstitutionRequest(hop_name="UnknownHop123", alpha_acid=10.0)

    result = get_hop_substitutions(request)

    assert result.original_hop == "UnknownHop123"
    assert len(result.substitutes) == 0


def test_get_hop_substitutions_case_insensitive():
    """Test that hop substitution lookup is case-insensitive."""
    request1 = HopSubstitutionRequest(hop_name="cascade", alpha_acid=5.5)
    request2 = HopSubstitutionRequest(hop_name="CASCADE", alpha_acid=5.5)
    request3 = HopSubstitutionRequest(hop_name="Cascade", alpha_acid=5.5)

    result1 = get_hop_substitutions(request1)
    result2 = get_hop_substitutions(request2)
    result3 = get_hop_substitutions(request3)

    # All should return same results with proper capitalization
    assert result1.original_hop == "Cascade"
    assert result2.original_hop == "Cascade"
    assert result3.original_hop == "Cascade"
    assert (
        len(result1.substitutes) == len(result2.substitutes) == len(result3.substitutes)
    )


def test_hop_schedule_reports_the_shared_tinseth_utilization():
    """One formula behind both numbers in a row.

    The endpoint used to carry its own copy of the utilization term, with
    ``2.71828 **`` where the IBU calculation used ``exp``. Since T12 both come
    from ``tinseth_utilization``, so the utilization shown next to an IBU is
    the utilization that produced it.
    """
    request = HopScheduleRequest(
        hops=[
            HopAddition(
                name="Magnum",
                alpha_acid=12.0,
                amount_g=28.0,
                time_min=60.0,
            ),
        ],
        batch_size_l=20.0,
        boil_gravity=1.050,
    )

    row = calculate_hop_schedule(request).hop_contributions[0]

    expected_utilization = tinseth_utilization(1.050, 60.0) * 100
    assert row.utilization == pytest.approx(round(expected_utilization, 1))
    # 0.12 * 28 g * 1000 * U / 20 L
    assert row.ibu == pytest.approx(
        round(0.12 * 28.0 * 1000.0 * tinseth_utilization(1.050, 60.0) / 20.0, 1)
    )
    assert row.amount_g == 28.0


@pytest.mark.parametrize(
    "form, factor", [("Pellet", 1.10), ("Whole", 1.0), ("Plug", 1.0), (None, 1.0)]
)
def test_a_pellet_gets_ten_percent_more_utilization(form, factor):
    """Brewfather's pellet factor, the same one the recipe IBU uses (#454)."""
    request = HopScheduleRequest(
        hops=[
            HopAddition(
                name="Magnum", alpha_acid=12.0, amount_g=28.0, time_min=60.0, form=form
            ),
        ],
        batch_size_l=20.0,
        boil_gravity=1.050,
    )

    row = calculate_hop_schedule(request).hop_contributions[0]

    utilization = tinseth_utilization(1.050, 60.0) * factor
    assert row.utilization == pytest.approx(round(utilization * 100, 1))
    assert row.ibu == pytest.approx(round(0.12 * 28.0 * 1000.0 * utilization / 20.0, 1))


def test_old_imperial_hop_schedule_shape_is_refused():
    """An ounce is not a gram and a gallon is not a litre."""
    with pytest.raises(ValidationError):
        HopScheduleRequest(
            hops=[
                HopAddition(
                    name="Magnum",
                    alpha_acid=12.0,
                    amount_oz=1.0,
                    time_min=60.0,
                ),
            ],
            batch_size_gal=5.0,
            boil_gravity=1.050,
        )
