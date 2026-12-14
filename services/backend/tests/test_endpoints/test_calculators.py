"""
Tests for calculator API endpoints.
"""

import pytest
from fastapi.testclient import TestClient
from main import app

client = TestClient(app, base_url="http://testserver/api")  # the API is under /api only (#378)


class TestABVEndpoint:
    """Tests for ABV calculator endpoint."""

    def test_calculate_abv_success(self):
        """Test successful ABV calculation."""
        response = client.post(
            "/calculators/abv",
            json={"original_gravity": 1.050, "final_gravity": 1.010},
        )
        assert response.status_code == 200
        data = response.json()
        assert "abv" in data
        assert data["abv"] == pytest.approx(5.25, rel=1e-4)


class TestIBUEndpoint:
    """
    Tests for IBU calculator endpoint.

    T12 moved this endpoint to grams and litres (#401), renaming ``weight_oz``
    to ``weight_g`` and ``batch_size_gal`` to ``batch_size_l``.
    """

    def test_calculate_ibu_success(self):
        """57 g of 12 % hops, 60 min, 20 L at 1.050 -- see the module test for
        where 78.9 comes from."""
        response = client.post(
            "/calculators/ibu",
            json={
                "alpha_acid": 12.0,
                "weight_g": 57.0,
                "boil_time_min": 60.0,
                "batch_size_l": 20.0,
                "gravity": 1.050,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["ibu"] == pytest.approx(78.887, abs=0.001)

    def test_calculate_ibu_zero_hops(self):
        """Test IBU calculation with zero hop weight."""
        response = client.post(
            "/calculators/ibu",
            json={
                "alpha_acid": 12.0,
                "weight_g": 0.0,
                "boil_time_min": 60.0,
                "batch_size_l": 20.0,
                "gravity": 1.050,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["ibu"] == 0.0

    def test_old_imperial_request_shape_is_refused(self):
        """The release-15 body must 422, not read 2 ounces as 2 grams.

        The refusal is the two renamed fields coming back as *missing*.
        ``WriteModel`` does not set ``extra="forbid"`` -- it only refuses
        non-finite numbers, bools and nulls -- so ``weight_oz`` itself is
        ignored rather than named. That is why a rename has to drop the old
        name: redefining it in place would have been accepted in silence.
        """
        response = client.post(
            "/calculators/ibu",
            json={
                "alpha_acid": 12.0,
                "weight_oz": 2.0,
                "boil_time_min": 60.0,
                "batch_size_gal": 5.0,
                "gravity": 1.050,
            },
        )
        assert response.status_code == 422
        missing = {
            tuple(item["loc"])
            for item in response.json()["detail"]
            if item["type"] == "missing"
        }
        assert ("body", "weight_g") in missing
        assert ("body", "batch_size_l") in missing


class TestSRMEndpoint:
    """
    Tests for the colour calculator endpoint.

    T12 moved this endpoint to kilograms and litres (#401) and added ``ebc``
    to the response, because EBC is the colour scale the rest of the app shows.
    """

    def test_calculate_srm_success(self):
        """4.5 kg of 3 degL malt in 20 L: 4.88 SRM, which is 9.62 EBC."""
        response = client.post(
            "/calculators/srm",
            json={
                "grain_color": 3.0,
                "grain_weight_kg": 4.5,
                "batch_size_l": 20.0,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["srm"] == pytest.approx(4.884, abs=0.001)
        assert data["ebc"] == pytest.approx(9.621, abs=0.001)

    def test_grain_colour_in_ebc_is_converted_before_morey(self):
        """The grist in #427: 5 kg of 10 EBC malt in 20 L is 13.3 EBC."""
        response = client.post(
            "/calculators/srm",
            json={
                "grain_color": 10.0,
                "color_unit": "ebc",
                "grain_weight_kg": 5.0,
                "batch_size_l": 20.0,
            },
        )
        assert response.status_code == 200
        assert response.json()["ebc"] == pytest.approx(13.26, abs=0.01)

    def test_an_unknown_colour_unit_is_refused(self):
        response = client.post(
            "/calculators/srm",
            json={
                "grain_color": 10.0,
                "color_unit": "plato",
                "grain_weight_kg": 5.0,
                "batch_size_l": 20.0,
            },
        )
        assert response.status_code == 422

    def test_ebc_is_srm_times_the_published_ratio(self):
        response = client.post(
            "/calculators/srm",
            json={
                "grain_color": 20.0,
                "grain_weight_kg": 5.5,
                "batch_size_l": 23.0,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["ebc"] == pytest.approx(data["srm"] * 1.97, rel=1e-9)

    def test_old_imperial_request_shape_is_refused(self):
        """The release-15 body must 422, not read 10 lbs as 10 kg."""
        response = client.post(
            "/calculators/srm",
            json={
                "grain_color": 3.0,
                "grain_weight_lbs": 10.0,
                "batch_size_gal": 5.0,
            },
        )
        assert response.status_code == 422
        missing = {
            tuple(item["loc"])
            for item in response.json()["detail"]
            if item["type"] == "missing"
        }
        assert ("body", "grain_weight_kg") in missing
        assert ("body", "batch_size_l") in missing


class TestStrikeWaterEndpoint:
    """
    Tests for strike water calculator endpoint.

    T12 moved this endpoint to kilograms, litres and Celsius (#401), and that
    move is what fixed the answer: the old imperial version applied the metric
    heat-ratio constant to a ratio in quarts per pound and overshot by a factor
    of 2.09. See the module tests for Palmer's worked example.
    """

    def test_calculate_strike_water_success(self):
        """5 kg at 20 C, 67 C target, 3 L/kg: 15 L at 73.4 C."""
        response = client.post(
            "/calculators/strike-water",
            json={
                "grain_weight_kg": 5.0,
                "mash_temp_c": 67.0,
                "grain_temp_c": 20.0,
                "water_to_grain_ratio": 3.0,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["volume_l"] == pytest.approx(15.0, rel=1e-9)
        assert data["temperature_c"] == pytest.approx(73.423, abs=0.001)

    def test_calculate_strike_water_default_ratio(self):
        """The default ratio is 3.0 L/kg since T12."""
        response = client.post(
            "/calculators/strike-water",
            json={
                "grain_weight_kg": 5.0,
                "mash_temp_c": 67.0,
                "grain_temp_c": 20.0,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["volume_l"] == pytest.approx(15.0, rel=1e-9)
        assert data["temperature_c"] == pytest.approx(73.423, abs=0.001)

    def test_old_imperial_request_shape_is_refused(self):
        """The release-15 body must 422, not mash at 67 Fahrenheit."""
        response = client.post(
            "/calculators/strike-water",
            json={
                "grain_weight_lbs": 11.0,
                "mash_temp_f": 152.0,
                "grain_temp_f": 68.0,
                "water_to_grain_ratio": 1.25,
            },
        )
        assert response.status_code == 422
        missing = {
            tuple(item["loc"])
            for item in response.json()["detail"]
            if item["type"] == "missing"
        }
        assert ("body", "grain_weight_kg") in missing
        assert ("body", "mash_temp_c") in missing
        assert ("body", "grain_temp_c") in missing

    def test_a_fahrenheit_mash_temperature_is_refused(self):
        """152 is Fahrenheit nobody converted; no mash reaches 152 C."""
        response = client.post(
            "/calculators/strike-water",
            json={
                "grain_weight_kg": 5.0,
                "mash_temp_c": 152.0,
                "grain_temp_c": 20.0,
            },
        )
        assert response.status_code == 422


class TestPrimingSugarEndpoint:
    """
    Tests for priming sugar calculator endpoint.

    Release 7 moved this endpoint from gallons to litres and added a required
    beer temperature (#398). The fields were renamed rather than redefined, so
    an old-shaped request is refused instead of silently reinterpreted; the
    tests at the bottom of this class hold that.
    """

    def test_calculate_priming_sugar_table(self):
        """The 19 L / 2.4 volumes / 20 C reference case, table sugar."""
        response = client.post(
            "/calculators/priming-sugar",
            json={
                "volume_l": 19.0,
                "carbonation_level": 2.4,
                "temp_c": 20.0,
                "sugar_type": "table",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["grams"] == pytest.approx(111.4, abs=1.0)
        assert data["oz"] == pytest.approx(3.93, abs=0.05)
        assert data["residual_co2_volumes"] == pytest.approx(0.861, abs=0.001)
        assert data["co2_volumes_to_add"] == pytest.approx(1.539, abs=0.001)

    def test_calculate_priming_sugar_corn(self):
        """The same case with corn sugar: more grams, not fewer."""
        response = client.post(
            "/calculators/priming-sugar",
            json={
                "volume_l": 19.0,
                "carbonation_level": 2.4,
                "temp_c": 20.0,
                "sugar_type": "corn",
            },
        )
        assert response.status_code == 200
        assert response.json()["grams"] == pytest.approx(129.0, abs=1.0)

    def test_calculate_priming_sugar_target_below_residual(self):
        """Zero grams and the residual that explains it -- never negative."""
        response = client.post(
            "/calculators/priming-sugar",
            json={
                "volume_l": 19.0,
                "carbonation_level": 1.0,
                "temp_c": 4.0,
                "sugar_type": "table",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["grams"] == 0.0
        assert data["co2_volumes_to_add"] == 0.0
        assert data["residual_co2_volumes"] == pytest.approx(1.483, abs=0.001)

    def test_old_gallons_request_shape_is_refused(self):
        """
        The release-6 request body. It must 422 on the missing volume_l and
        temp_c rather than be read as litres.
        """
        response = client.post(
            "/calculators/priming-sugar",
            json={
                "volume_gal": 5.0,
                "carbonation_level": 2.4,
                "sugar_type": "table",
            },
        )
        assert response.status_code == 422
        missing = {
            tuple(item["loc"]) for item in response.json()["detail"]
        }
        assert ("body", "volume_l") in missing
        assert ("body", "temp_c") in missing

    def test_priming_sugar_rejects_fahrenheit_temperature(self):
        """68 would be a 68 C beer; the range check refuses it."""
        response = client.post(
            "/calculators/priming-sugar",
            json={
                "volume_l": 19.0,
                "carbonation_level": 2.4,
                "temp_c": 68.0,
            },
        )
        assert response.status_code == 422

    def test_priming_sugar_invalid_sugar_type(self):
        response = client.post(
            "/calculators/priming-sugar",
            json={
                "volume_l": 19.0,
                "carbonation_level": 2.4,
                "temp_c": 20.0,
                "sugar_type": "maple",
            },
        )
        assert response.status_code == 422


class TestYeastStarterEndpoint:
    """
    Tests for yeast starter calculator endpoint.

    T12 moved this endpoint to litres (#401): ``volume_gal`` -> ``volume_l``.
    """

    def test_calculate_yeast_starter_success(self):
        """20 L at 1.050 is 12.39 degP, so 0.75 * 20 * 12.39 = 185.8 billion
        cells at the standard ale pitch rate. (12.5 and 187.5 before #542,
        by the points / 4 rule.)"""
        response = client.post(
            "/calculators/yeast-starter",
            json={
                "og": 1.050,
                "volume_l": 20.0,
                "yeast_age_months": 2.0,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["cells_needed_billions"] == pytest.approx(185.78, abs=0.01)
        assert "starter_size_ml" in data
        assert data["packages"] >= 1

    def test_the_starter_is_not_always_a_litre(self):
        """#542: every answer used to be 1000 mL. 20 L at 1.060 with one
        fresh pack needs 121 billion more cells: 1211 mL."""
        response = client.post(
            "/calculators/yeast-starter",
            json={"og": 1.060, "volume_l": 20.0, "yeast_age_months": 0},
        )
        assert response.status_code == 200
        assert response.json()["starter_size_ml"] == 1211

    def test_a_gravity_of_water_is_a_422(self):
        response = client.post(
            "/calculators/yeast-starter",
            json={"og": 1.000, "volume_l": 20.0, "yeast_age_months": 0},
        )
        assert response.status_code == 422
        assert response.json()["detail"] == "og must be greater than 1.0"

    def test_lager_pitch_rate_doubles_the_cells(self):
        """0.75 for ales, 1.5 for lagers (White and Zainasheff, "Yeast")."""
        body = {"og": 1.050, "volume_l": 20.0, "yeast_age_months": 0}
        ale = client.post("/calculators/yeast-starter", json=body).json()
        lager = client.post(
            "/calculators/yeast-starter", json={**body, "pitch_rate": 1.5}
        ).json()
        assert ale["cells_needed_billions"] == pytest.approx(185.78, abs=0.01)
        assert lager["cells_needed_billions"] == pytest.approx(371.56, abs=0.01)
        assert (ale["packages"], lager["packages"]) == (2, 4)

    def test_a_200_billion_pack_needs_fewer_packs_and_a_smaller_starter(self):
        """A lager pitch of 20 L at 1.050 is 371.56 billion cells: two 200
        billion packs straight, or one and a starter that grows the other
        171.56 billion, 1716 mL. With 100 billion packs: 4, and 2716 mL."""
        body = {
            "og": 1.050,
            "volume_l": 20.0,
            "yeast_age_months": 0,
            "pitch_rate": 1.5,
        }
        small = client.post("/calculators/yeast-starter", json=body).json()
        big = client.post(
            "/calculators/yeast-starter",
            json={**body, "cells_per_package_billions": 200},
        ).json()
        assert (small["packages"], small["starter_size_ml"]) == (4, 2716)
        assert (big["packages"], big["starter_size_ml"]) == (2, 1716)
        assert big["cells_needed_billions"] == small["cells_needed_billions"]
        assert big["gravity_plato"] == small["gravity_plato"]

    def test_the_yeast_age_comes_off_the_package_size(self):
        """Two months old, a 200 billion pack holds 120 billion: 185.78
        billion is two packs, or one and 65.78 billion grown (the 1 L floor)."""
        response = client.post(
            "/calculators/yeast-starter",
            json={
                "og": 1.050,
                "volume_l": 20.0,
                "yeast_age_months": 2,
                "cells_per_package_billions": 200,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert (data["packages"], data["starter_size_ml"]) == (2, 1000)

    @pytest.mark.parametrize("size", [0, -100, 9.9, 500.1, 100e9, "lots"])
    def test_a_package_size_out_of_bounds_is_a_422(self, size):
        """10 to 500 billion: a small dry sachet to the biggest pouch. A
        count in cells or millions is refused rather than answered."""
        response = client.post(
            "/calculators/yeast-starter",
            json={
                "og": 1.050,
                "volume_l": 20.0,
                "yeast_age_months": 0,
                "cells_per_package_billions": size,
            },
        )
        assert response.status_code == 422
        locs = {tuple(item["loc"]) for item in response.json()["detail"]}
        assert ("body", "cells_per_package_billions") in locs

    @pytest.mark.parametrize("size", [10, 500])
    def test_the_package_size_bounds_are_inclusive(self, size):
        response = client.post(
            "/calculators/yeast-starter",
            json={
                "og": 1.050,
                "volume_l": 20.0,
                "yeast_age_months": 0,
                "cells_per_package_billions": size,
            },
        )
        assert response.status_code == 200

    def test_calculate_yeast_starter_with_target(self):
        """Test yeast starter calculation with custom target."""
        response = client.post(
            "/calculators/yeast-starter",
            json={
                "og": 1.050,
                "volume_l": 20.0,
                "yeast_age_months": 0.0,
                "target_cell_count": 200.0,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["cells_needed_billions"] == pytest.approx(200.0, rel=1e-4)

    def test_old_gallons_request_shape_is_refused(self):
        """The release-15 body must 422, not pitch 20 L as 20 gallons."""
        response = client.post(
            "/calculators/yeast-starter",
            json={
                "og": 1.050,
                "volume_gal": 5.0,
                "yeast_age_months": 2.0,
            },
        )
        assert response.status_code == 422
        missing = {
            tuple(item["loc"])
            for item in response.json()["detail"]
            if item["type"] == "missing"
        }
        assert ("body", "volume_l") in missing


class TestDilutionEndpoint:
    """
    Tests for dilution calculator endpoint.

    T12 moved this endpoint to litres (#401): ``current_volume_gal`` ->
    ``current_volume_l``, and both response fields with it. C1*V1 = C2*V2 is
    unit-agnostic, so the arithmetic is unchanged.
    """

    def test_calculate_dilution_success(self):
        """20 L of 1.060 down to 1.050 is 24 L total, so 4 L of water."""
        response = client.post(
            "/calculators/dilution",
            json={
                "current_og": 1.060,
                "current_volume_l": 20.0,
                "target_og": 1.050,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["water_to_add_l"] == pytest.approx(4.0, abs=1e-9)
        assert data["final_volume_l"] == pytest.approx(24.0, abs=1e-9)

    def test_calculate_dilution_no_dilution_needed(self):
        """Test dilution calculation when no dilution is needed."""
        response = client.post(
            "/calculators/dilution",
            json={
                "current_og": 1.050,
                "current_volume_l": 20.0,
                "target_og": 1.060,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["water_to_add_l"] == 0.0
        assert data["final_volume_l"] == 20.0

    def test_old_gallons_request_shape_is_refused(self):
        """The release-15 body must 422."""
        response = client.post(
            "/calculators/dilution",
            json={
                "current_og": 1.060,
                "current_volume_gal": 5.0,
                "target_og": 1.050,
            },
        )
        assert response.status_code == 422
        missing = {
            tuple(item["loc"])
            for item in response.json()["detail"]
            if item["type"] == "missing"
        }
        assert ("body", "current_volume_l") in missing


class TestCarbonationEndpoint:
    """
    Tests for carbonation calculator endpoint.

    Release 7 moved this endpoint from Fahrenheit to Celsius (#397), renaming
    ``temp_f`` to ``temp_c`` so an old-shaped request is refused rather than
    read as 38 C.
    """

    def test_calculate_carbonation_success(self):
        """
        3.33 C (38 F) at 2.5 volumes. This returned 0.0 psi in release 6.
        The ASBC chart puts it between 11 and 12 psi.
        """
        response = client.post(
            "/calculators/carbonation",
            json={
                "temp_c": 3.3333333,
                "co2_volumes": 2.5,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["psi"] == pytest.approx(11.25, abs=0.01)
        assert data["bar"] == pytest.approx(0.775, abs=0.01)

    def test_calculate_carbonation_temperature_effect(self):
        """Test that higher temperature requires higher pressure."""
        cold_response = client.post(
            "/calculators/carbonation",
            json={"temp_c": 3.3333333, "co2_volumes": 2.5},
        )
        warm_response = client.post(
            "/calculators/carbonation",
            json={"temp_c": 20.0, "co2_volumes": 2.5},
        )

        assert cold_response.status_code == 200
        assert warm_response.status_code == 200

        cold_data = cold_response.json()
        warm_data = warm_response.json()

        assert warm_data["psi"] > cold_data["psi"]
        # Real values, not an ordering that 0.0 would also satisfy.
        assert cold_data["psi"] == pytest.approx(11.25, abs=0.01)
        assert warm_data["psi"] == pytest.approx(27.65, abs=0.01)

    def test_calculate_carbonation_accepts_zero_celsius(self):
        """
        0 C is an ordinary keg temperature. The old field carried ``ge=0``,
        which was only sound because it meant 0 Fahrenheit.
        """
        response = client.post(
            "/calculators/carbonation",
            json={"temp_c": 0.0, "co2_volumes": 2.4},
        )
        assert response.status_code == 200
        assert response.json()["psi"] == pytest.approx(7.27, abs=0.01)

    def test_old_fahrenheit_request_shape_is_refused(self):
        """The release-6 request body must 422, not be read as Celsius."""
        response = client.post(
            "/calculators/carbonation",
            json={"temp_f": 38.0, "co2_volumes": 2.5},
        )
        assert response.status_code == 422
        missing = {tuple(item["loc"]) for item in response.json()["detail"]}
        assert ("body", "temp_c") in missing


class TestWaterChemistryEndpoint:
    """
    Mash pH from the water and the grain bill (GitHub #429).

    The model itself is pinned in ``tests/test_modules/test_mash_ph.py``; these
    are about the request and the answer the endpoint gives.
    """

    WATER = {
        "calcium": 50,
        "magnesium": 10,
        "sodium": 15,
        "chloride": 60,
        "sulfate": 120,
        "bicarbonate": 80,
    }

    def _post(self, grist, **extra):
        return client.post(
            "/calculators/water-chemistry",
            json={
                "water_profile": self.WATER,
                "grist": grist,
                "color_unit": "ebc",
                **extra,
            },
        )

    def test_estimates_mash_ph_from_water_and_grist(self):
        response = self._post(
            [{"name": "Pilsner", "weight_kg": 5.0, "color": 3.5}],
            mash_water_l=15.0,
        )
        assert response.status_code == 200
        data = response.json()
        # Kolbach, in Palmer's ion form: 65.6 - 50/1.4 - 10/1.7 = 24 ppm.
        assert data["residual_alkalinity"] == pytest.approx(24.0, abs=0.1)
        assert data["residual_alkalinity_meq_l"] == pytest.approx(0.481, abs=0.001)
        assert data["grist_ph"] == pytest.approx(5.75)
        assert data["mash_thickness_l_per_kg"] == pytest.approx(3.0)
        assert data["estimated_ph"] == pytest.approx(5.775, abs=0.001)
        assert data["ph_target"] == 5.4
        assert data["ph_difference"] == pytest.approx(0.375, abs=0.001)
        assert data["uncertainty_ph"] == 0.15
        assert data["malts"][0]["kind"] == "base"
        assert data["notes"] == []

    def test_the_grain_bill_changes_the_answer(self):
        """What #429 was filed for: a pale grist and a stout got the same pH."""
        pale = self._post(
            [{"name": "Pale ale", "weight_kg": 5.0, "color": 6}], mash_water_l=15.0
        ).json()
        stout = self._post(
            [
                {"name": "Pale ale", "weight_kg": 4.0, "color": 6},
                {"name": "Crystal", "weight_kg": 0.5, "color": 150},
                {"name": "Roasted barley", "weight_kg": 0.5, "color": 1200},
            ],
            mash_water_l=15.0,
        ).json()
        assert stout["estimated_ph"] < pale["estimated_ph"] - 0.15
        assert [m["kind"] for m in stout["malts"]] == ["base", "crystal", "roast"]

    def test_the_old_request_shape_is_refused(self):
        """``grain_bill_kg`` was validated and then ignored. It is gone, and a
        body that still sends it is told so rather than answered without it."""
        response = client.post(
            "/calculators/water-chemistry",
            json={
                "water_profile": self.WATER,
                "grain_bill_kg": 5.0,
                "target_ph": 5.4,
            },
        )
        assert response.status_code == 422
        errors = {(e["type"], e["loc"][-1]) for e in response.json()["detail"]}
        assert ("extra_forbidden", "grain_bill_kg") in errors
        assert ("missing", "grist") in errors
        assert ("missing", "color_unit") in errors

    def test_the_colour_unit_has_to_be_said(self):
        response = client.post(
            "/calculators/water-chemistry",
            json={
                "water_profile": self.WATER,
                "grist": [{"weight_kg": 5.0, "color": 3.5}],
            },
        )
        assert response.status_code == 422

    def test_an_unknown_ion_and_an_empty_grain_bill_are_refused(self):
        response = client.post(
            "/calculators/water-chemistry",
            json={
                "water_profile": {**self.WATER, "iron": 1},
                "grist": [{"weight_kg": 5.0, "color": 3.5}],
                "color_unit": "ebc",
            },
        )
        assert response.status_code == 422
        assert self._post([]).status_code == 422

    def test_a_grain_bill_of_only_sugar_is_a_422_with_a_sentence(self):
        """Not a 500: the module's refusal reaches the brewer in words."""
        response = self._post([{"name": "Dextrose", "weight_kg": 1.0, "color": 0}])
        assert response.status_code == 422
        assert "at least one malt" in response.json()["detail"]


class TestRefusalsAreNot500s:
    """A relation between two fields the schema cannot express (#428).

    These came back as a bare 500 while the endpoints had no caller. The Tools
    tabs call them now, so the brewer gets the reason.
    """

    def test_abv_with_a_final_gravity_above_the_original(self):
        response = client.post(
            "/calculators/abv",
            json={"original_gravity": 1.010, "final_gravity": 1.050},
        )
        assert response.status_code == 422
        assert "greater than final_gravity" in response.json()["detail"]

    def test_dilution_to_the_gravity_of_water(self):
        """1.000 has no gravity points; this used to divide by zero."""
        response = client.post(
            "/calculators/dilution",
            json={"current_og": 1.060, "current_volume_l": 20.0, "target_og": 1.0},
        )
        assert response.status_code == 422
