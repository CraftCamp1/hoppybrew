"""Pressure said in psi and bar (owner, 12 Dec 2026: "both pressure types
everywhere, psi and bar").

The notes HoppyBrew writes itself (``modules/batch_annotations``: "Plan: Free
rise", "Target 20 °C, ...") carry both units, worded as the frontend's
``lib/pressure.ts`` words them: psi to at most 1 decimal, bar to 2, the
install's preferred unit first.
"""

import pytest

from Database.Models.app_settings import AppSettings
from modules import brewing_calculations, pressure_format
from modules.pressure_format import format_pressure, pressure_unit_first


def test_it_converts_with_the_one_shared_factor():
    assert pressure_format.PSI_TO_BAR is brewing_calculations.PSI_TO_BAR


@pytest.mark.parametrize(
    "psi, text",
    [
        (10, "10 psi (0.69 bar)"),
        (12, "12 psi (0.83 bar)"),
        (10.8, "10.8 psi (0.74 bar)"),
        (11.86, "11.9 psi (0.82 bar)"),
        (14.96, "15 psi (1.03 bar)"),
        # A DECIMAL(5, 2) column hands back a Decimal or a string.
        ("15.00", "15 psi (1.03 bar)"),
        # A valve wide open is a pressure, not "no pressure".
        (0, "0 psi (0.00 bar)"),
    ],
)
def test_psi_first_then_bar_in_brackets(psi, text):
    assert format_pressure(psi) == text


def test_bar_first_when_that_is_the_preference():
    assert format_pressure(10, first="bar") == "0.69 bar (10 psi)"


@pytest.mark.parametrize("psi", [None, "", "abc", float("nan")])
def test_no_pressure_is_none(psi):
    assert format_pressure(psi) is None


def test_the_preferred_unit_is_psi_until_the_install_says_bar(db_session):
    assert pressure_unit_first(db_session) == "psi"

    db_session.add(AppSettings(id=1, preferences={"pressureUnit": "bar"}))
    db_session.commit()
    assert pressure_unit_first(db_session) == "bar"


def test_an_unknown_stored_unit_falls_back_to_psi(db_session):
    db_session.add(AppSettings(id=1, preferences={"pressureUnit": "kPa"}))
    db_session.commit()
    assert pressure_unit_first(db_session) == "psi"
