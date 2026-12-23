"""A Brewfather batch's packaging record lands in the packaging columns (#656).

Until #656 only the one-time ``0065`` backfill copied ``bottlingDate`` and the
other packaging fields into ``batches``; a batch imported later had no
packaging record, so it could not be completed again once moved back (#655).
"""

import copy
import json
from datetime import date

import pytest

import Database.Models as models
from modules.brewfather_importer import import_brewfather_export
from modules.brewfather_packaging import bottling_day, packaging_values
from tests.test_modules.test_imported_batch_rows import _export

# 2021-04-28 22:00 UTC: a date-only entry, midnight of the 29th in Oslo.
LOCAL_MIDNIGHT = 1619647200000
# 2022-04-26 20:07:31 UTC: 22:07 the same day in Oslo.
EVENING = 1651003651239


def _blob(**overrides):
    blob = {
        "bottlingDate": LOCAL_MIDNIGHT,
        "carbonation": {"type": "Keg (Force)", "force": 10.8},
        "measured": {"measuredOg": 1.055, "measuredFg": 1.012, "measuredAbv": 5.6},
    }
    blob.update(overrides)
    return blob


# --- the mapping ------------------------------------------------------------


def test_bottling_date_is_the_day_in_oslo():
    assert bottling_day(LOCAL_MIDNIGHT) == date(2021, 4, 29)
    assert bottling_day(EVENING) == date(2022, 4, 26)


@pytest.mark.parametrize("unset", [None, 0, "", "soon", True])
def test_an_unset_bottling_date_is_no_date(unset):
    assert bottling_day(unset) is None


def test_a_force_carbonated_keg():
    assert packaging_values(_blob(), "complete") == {
        "packaging_date": date(2021, 4, 29),
        "carbonation_method": "forced",
        "package_type": "keg",
        "measured_og": 1.055,
        "measured_fg": 1.012,
        "measured_abv": 5.6,
    }


def test_a_primed_batch_has_no_package_type_and_its_temperature_is_priming():
    values = packaging_values(
        _blob(
            carbonation={"type": "Sugar", "force": None},
            measured={"measuredBottlingTemp": 20, "measuredBottlingSize": 19.5},
        ),
        "archived",
    )
    assert values["carbonation_method"] == "priming"
    assert "package_type" not in values
    assert values["priming_temp_c"] == 20.0
    assert "carb_temp_c" not in values
    assert values["packaged_volume_l"] == 19.5


def test_a_kegged_batch_temperature_is_the_carbonation_temperature():
    values = packaging_values(
        _blob(measured={"measuredBottlingTemp": 4}), "complete"
    )
    assert values["carb_temp_c"] == 4.0
    assert "priming_temp_c" not in values


def test_an_unknown_carbonation_type_writes_neither_method_nor_package():
    values = packaging_values(
        _blob(carbonation={"type": "Keg", "force": 2.4}), "complete"
    )
    assert "carbonation_method" not in values
    assert "package_type" not in values
    assert values["packaging_date"] == date(2021, 4, 29)


def test_the_keg_pressure_is_never_written():
    values = packaging_values(_blob(), "complete")
    assert "carb_pressure_psi" not in values


def test_an_og_of_one_is_a_placeholder():
    values = packaging_values(_blob(measured={"measuredOg": 1}), "complete")
    assert "measured_og" not in values


def test_a_blob_stored_as_text_is_read_too():
    assert packaging_values(json.dumps(_blob()), "complete")["package_type"] == "keg"


@pytest.mark.parametrize("status", ["planning", "brewing", "fermenting"])
def test_a_batch_not_yet_packaged_gets_no_packaging_record(status):
    assert packaging_values(_blob(), status) == {}


@pytest.mark.parametrize("status", ["conditioning", "packaging", "complete", "archived"])
def test_a_packaged_batch_gets_one(status):
    assert packaging_values(_blob(), status)["packaging_date"] == date(2021, 4, 29)


def test_nothing_to_map_is_an_empty_record():
    assert packaging_values({}, "complete") == {}
    assert packaging_values(None, "complete") == {}


# --- the importer ------------------------------------------------------------


def _packaged_export(status="completed", **fields):
    export = _export()
    batch = export["data"]["batches"][0]
    batch.update(
        {
            "status": status,
            "bottlingDate": EVENING,
            "carbonationType": "Keg (Force)",
            "carbonationForce": 10.8,
            "measuredOg": 1.050,
            "measuredFg": 1.010,
            "measuredAbv": 5.25,
            "measuredBottlingSize": 19,
            "measuredBottlingTemp": 3,
        }
    )
    batch.update(fields)
    return export


def _import(db, export):
    import_brewfather_export(db, copy.deepcopy(export))
    db.commit()
    return db.query(models.Batches).order_by(models.Batches.id).all()


def test_an_imported_completed_batch_has_its_packaging_record(db_session):
    (batch,) = _import(db_session, _packaged_export())
    assert batch.status == "complete"
    assert batch.packaging_date == date(2022, 4, 26)
    assert batch.carbonation_method == "forced"
    assert batch.package_type == "keg"
    assert batch.measured_og == pytest.approx(1.050)
    assert batch.measured_fg == pytest.approx(1.010)
    assert batch.measured_abv == pytest.approx(5.25)
    assert batch.packaged_volume_l == pytest.approx(19)
    # One total, as Brewfather has it: an import says nothing about how the
    # kegs were filled, so it lists none (``batch_kegs``, 0101).
    assert batch.kegs == []
    assert db_session.query(models.BatchKeg).count() == 0
    assert batch.carb_temp_c == pytest.approx(3)
    assert batch.priming_temp_c is None
    assert batch.carb_pressure_psi is None
    assert batch.ready_to_drink_date is None
    # The raw record is still stored as it was.
    assert batch.brewfather_data["bottlingDate"] == EVENING


def test_an_imported_primed_batch(db_session):
    (batch,) = _import(
        db_session, _packaged_export(status="archived", carbonationType="Sugar")
    )
    assert batch.carbonation_method == "priming"
    assert batch.package_type is None
    assert batch.priming_temp_c == pytest.approx(3)
    assert batch.carb_temp_c is None


def test_an_imported_fermenting_batch_has_no_packaging_record(db_session):
    (batch,) = _import(db_session, _packaged_export(status="fermenting"))
    assert batch.status == "fermenting"
    assert batch.packaging_date is None
    assert batch.carbonation_method is None
    assert batch.measured_og is None


def test_an_imported_batch_without_a_bottling_date_has_no_packaging_date(db_session):
    export = _packaged_export()
    del export["data"]["batches"][0]["bottlingDate"]
    (batch,) = _import(db_session, export)
    assert batch.packaging_date is None
    assert batch.carbonation_method == "forced"


# --- the batch notes and the tasting record (as 0068 and 0070) ---------------


def test_an_imported_batch_has_its_notes_and_tasting_record(db_session):
    (batch,) = _import(
        db_session,
        _packaged_export(
            batchNotes="  Forgot the Irish moss.  ",
            tasteNotes="Crisp, a little sulphur.",
            tasteRating=81,
        ),
    )
    assert batch.notes == "Forgot the Irish moss."
    assert batch.taste_notes == "Crisp, a little sulphur."
    assert batch.taste_rating == 81
    # Also as a tasting; Brewfather has no date for it.
    (tasting,) = batch.tastings
    assert (tasting.notes, tasting.rating) == ("Crisp, a little sulphur.", 81)
    assert tasting.tasted_at is None and tasting.flavours is None


@pytest.mark.parametrize("rating", [0, None, True, "90", 101, -3])
def test_a_rating_that_is_not_one_is_left_unset(db_session, rating):
    (batch,) = _import(db_session, _packaged_export(tasteRating=rating))
    assert batch.taste_rating is None


def test_a_half_rating_is_rounded(db_session):
    (batch,) = _import(db_session, _packaged_export(tasteRating=4.6))
    assert batch.taste_rating == 5


@pytest.mark.parametrize("empty", ["", "   ", None, 7])
def test_an_empty_note_is_left_unset(db_session, empty):
    (batch,) = _import(
        db_session, _packaged_export(batchNotes=empty, tasteNotes=empty)
    )
    assert batch.notes is None
    assert batch.taste_notes is None
    assert batch.tastings == []


def test_a_fermenting_batch_keeps_its_notes(db_session):
    (batch,) = _import(
        db_session, _packaged_export(status="fermenting", batchNotes="Pitched warm")
    )
    assert batch.notes == "Pitched warm"
