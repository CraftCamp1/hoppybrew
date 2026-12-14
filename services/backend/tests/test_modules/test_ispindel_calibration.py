"""The calibration maths, without the API (``modules/ispindel_calibration``).

The reference case is batch 34 on 7 Dec 2026: iSpindel 1 floating in wort of
OG 1.060 at a tilt of 61.97405 degrees, reporting 19.2749 Plato on the
firmware's default polynomial.
"""

import pytest

from modules import ispindel_calibration as cal
from modules.unit_conversions import plato_to_sg

DEFAULT = "-0.00031*tilt^2+0.557*tilt-14.054"
DEVICE = {"polynomial": DEFAULT, "output": "plato", "temp_units": "C"}


# --- parsing ---------------------------------------------------------------------


def test_parses_the_firmware_default():
    assert cal.parse_polynomial(DEFAULT) == pytest.approx([-14.054, 0.557, -0.00031, 0.0])


@pytest.mark.parametrize(
    "text, expected",
    [
        ("1.2e-05*tilt*tilt*tilt - 0.0011 * tilt**2 + tilt + 0.9", [0.9, 1.0, -0.0011, 1.2e-05]),
        ("0.000012*tilt^3-0.0011*tilt^2+0.03*tilt+0.9", [0.9, 0.03, -0.0011, 0.000012]),
        ("-tilt+5", [5.0, -1.0, 0.0, 0.0]),
        ("2.5E-3*TILT^2", [0.0, 0.0, 0.0025, 0.0]),
        ("1.0", [1.0, 0.0, 0.0, 0.0]),
    ],
)
def test_parses_the_spellings_calculators_produce(text, expected):
    assert cal.parse_polynomial(text) == pytest.approx(expected)


@pytest.mark.parametrize(
    "text",
    ["", "   ", "__import__('os')", "tilt^4", "sqrt(tilt)", "2*tilt^x", "1++", "tilt*", "3*temp"],
)
def test_refuses_anything_that_is_not_a_polynomial(text):
    with pytest.raises(cal.CalibrationError):
        cal.parse_polynomial(text)


def test_base_polynomial_falls_back_to_the_firmware_default():
    text, coefficients, unit = cal.base_polynomial({"polynomial": "os.system('x')"}, "sg")
    assert text == cal.FIRMWARE_DEFAULT_POLYNOMIAL
    assert unit == "plato"
    text, _, unit = cal.base_polynomial(None, None)
    assert text == cal.FIRMWARE_DEFAULT_POLYNOMIAL and unit == "plato"


def test_base_polynomial_unit_follows_output_then_device_unit():
    assert cal.base_polynomial({"polynomial": "1+0.001*tilt"}, "sg")[2] == "sg"
    assert cal.base_polynomial({"polynomial": "1+0.001*tilt", "output": "plato"}, "sg")[2] == "plato"
    assert cal.base_polynomial({"polynomial": "1+0.3*tilt"}, "plato")[2] == "plato"


def test_sg_to_plato_inverts_plato_to_sg():
    for plato in (0.0, 4.7, 14.74, 25.0):
        assert cal.sg_to_plato(plato_to_sg(plato)) == pytest.approx(plato, abs=1e-9)


# --- fitting -------------------------------------------------------------------


def test_one_point_shifts_the_device_polynomial_through_it():
    """Batch 34: the device's curve, moved down until 61.97 degrees reads 1.060."""
    fit = cal.fit_points(
        [{"angle": 61.97405, "gravity_sg": 1.060}], calibration_data=DEVICE, gravity_unit="plato"
    )
    assert fit["method"] == "offset"
    assert fit["unit"] == "plato"
    assert fit["base_polynomial"] == DEFAULT
    # Only the constant moved.
    assert fit["coefficients"][1:] == pytest.approx([0.557, -0.00031, 0.0])
    assert cal.fitted_sg(fit, 61.97405) == pytest.approx(1.060, abs=1e-9)
    # Before: the same tilt read 19.27 Plato, about 1.079.
    assert plato_to_sg(cal.evaluate([-14.054, 0.557, -0.00031], 61.97405)) == pytest.approx(1.0798, abs=1e-4)
    assert cal.residuals(fit)[0]["residual_sg"] == pytest.approx(0.0, abs=1e-9)


def test_one_point_on_an_sg_polynomial_shifts_in_sg():
    fit = cal.fit_points(
        [{"angle": 40.0, "gravity_sg": 1.040}],
        calibration_data={"polynomial": "0.9+0.004*tilt"},
        gravity_unit="sg",
    )
    assert fit["unit"] == "sg"
    assert fit["coefficients"][1] == pytest.approx(0.004)
    assert cal.fitted_sg(fit, 40.0) == pytest.approx(1.040)


def test_two_points_are_a_straight_line_through_both():
    fit = cal.fit_points([{"angle": 25.0, "gravity_sg": 1.000}, {"angle": 62.0, "gravity_sg": 1.060}])
    assert fit["method"] == "linear"
    assert fit["unit"] == "sg"
    assert fit["coefficients"][2:] == pytest.approx([0.0, 0.0])
    assert cal.fitted_sg(fit, 25.0) == pytest.approx(1.000)
    assert cal.fitted_sg(fit, 62.0) == pytest.approx(1.060)
    assert cal.fitted_sg(fit, 43.5) == pytest.approx(1.030)


def test_three_points_fit_a_quadratic_exactly():
    truth = [0.97, 0.001, 6e-06, 0.0]
    points = [{"angle": a, "gravity_sg": cal.evaluate(truth, a)} for a in (25.0, 45.0, 70.0)]
    fit = cal.fit_points(points)
    assert fit["method"] == "quadratic"
    assert fit["coefficients"] == pytest.approx(truth, rel=1e-6, abs=1e-12)
    for row in cal.residuals(fit):
        assert row["residual_sg"] == pytest.approx(0.0, abs=1e-9)


def test_more_points_are_least_squares():
    truth = [0.97, 0.001, 6e-06, 0.0]
    noise = [0.0004, -0.0003, 0.0002, -0.0004, 0.0001]
    angles = [25.0, 38.0, 50.0, 62.0, 72.0]
    points = [{"angle": a, "gravity_sg": cal.evaluate(truth, a) + e} for a, e in zip(angles, noise)]
    fit = cal.fit_points(points)
    assert fit["method"] == "quadratic"
    # Residuals are small but not all zero, and they sum to ~0 (least squares
    # with a constant term).
    rows = cal.residuals(fit)
    assert max(abs(r["residual_sg"]) for r in rows) < 0.001
    assert sum(r["residual_sg"] for r in rows) == pytest.approx(0.0, abs=1e-9)


def test_points_keep_their_provenance():
    fit = cal.fit_points(
        [{"angle": 61.0, "gravity_sg": 1.060, "source": "latest_reading", "reading_id": 28, "note": "OG"}]
    )
    point = fit["points"][0]
    assert point["source"] == "latest_reading"
    assert point["reading_id"] == 28
    assert point["note"] == "OG"
    assert fit["fitted_at"]


@pytest.mark.parametrize(
    "points, message",
    [
        ([], "at least one point"),
        ([{"angle": 95.0, "gravity_sg": 1.050}], "outside 0-90"),
        ([{"angle": -1.0, "gravity_sg": 1.050}], "outside 0-90"),
        ([{"angle": 60.0, "gravity_sg": 14.7}], "not Plato"),
        ([{"angle": 60.0, "gravity_sg": 0.98}], "outside"),
        ([{"angle": 60.0}], "needs a tilt"),
        ([{"angle": 60.0, "gravity_sg": 1.06}, {"angle": 60.01, "gravity_sg": 1.05}], "same tilt"),
        ([{"angle": 20.0 + i, "gravity_sg": 1.0} for i in range(21)], "At most"),
    ],
)
def test_refuses_points_it_cannot_fit(points, message):
    with pytest.raises(cal.CalibrationError, match=message):
        cal.fit_points(points)


def test_fitted_sg_never_raises():
    assert cal.fitted_sg(None, 60.0) is None
    assert cal.fitted_sg({"coefficients": [1.0]}, None) is None
    assert cal.fitted_sg({"coefficients": "nonsense"}, 60.0) is None
    assert cal.fitted_sg({"coefficients": ["x"]}, 60.0) is None
    assert cal.fitted_sg({"coefficients": [1e308, 1e308]}, 1e10) is None


def test_formula_reads_like_a_formula():
    assert cal.formula([0.97, 0.001, 0.0, 0.0], "sg") == "SG = 0.001*tilt + 0.97"
    assert cal.formula([-18.59, 0.557, -0.00031, 0.0], "plato") == "Plato = -0.00031*tilt^2 + 0.557*tilt - 18.59"
