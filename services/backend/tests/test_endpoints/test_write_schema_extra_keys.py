"""A key a request body does not declare (GitHub #430).

``WriteModel`` refuses a non-finite number, ``true`` for a number, a null on a
NOT NULL column -- and, since #430, a key its schema does not declare. Before,
a typo, a field from an older client or a half-finished rename was a 200 that
did less than it was asked to; now it is a 422 naming the key.

It could not simply be switched on: the app's own pages sent keys the schemas
do not know (several saved by sending back the object they read), and a 422
there is a page the brewer can no longer save. So before the switch every
frontend caller of every write endpoint was read, the stray keys were fixed at
the source, and the result is written down here:

* ``test_every_request_body_refuses_unknown_keys`` reads the route table: every
  model reachable from a POST/PUT/PATCH body forbids extra keys, except the
  ones in ``STORES_UNKNOWN_KEYS``, which say why.
* ``AS_THE_APP_SENDS_IT`` is the audit: for each schema the frontend calls, the
  keys the page really sends. If a schema drops a field the page still sends,
  that test fails here instead of as a 422 in the browser.
* ``composables/writePayload.ts`` holds the field lists the pages that save a
  fetched row pick from; ``test_the_frontend_s_field_lists_match_the_schemas``
  holds them to the schemas.
* A read schema that inherits a write base must *not* forbid: a handler that
  returns a dict with one key too many would answer 500.
"""

import inspect
import json
import re
import typing
from pathlib import Path

import pytest
from fastapi.routing import APIRoute
from pydantic import BaseModel, ValidationError

from Database.Schemas.device_ingest import ISPINDEL_EXAMPLE, ISpindelReading
from Database.Schemas.strict_input import WriteModel
from main import app


# --------------------------------------------------------------------------- #
# The route table, sorted
# --------------------------------------------------------------------------- #

#: Bodies that *keep* unknown keys, on purpose. A hydrometer runs firmware
#: nobody here controls, and forks add fields: the reading is stored with them
#: rather than refused over them.
STORES_UNKNOWN_KEYS = {"ISpindelReading"}


def _models_in(annotation, seen):
    """Every pydantic model reachable from a type annotation, nested ones too."""
    if inspect.isclass(annotation) and issubclass(annotation, BaseModel):
        if annotation not in seen:
            seen.add(annotation)
            for field in annotation.model_fields.values():
                _models_in(field.annotation, seen)
    else:
        for arg in typing.get_args(annotation):
            _models_in(arg, seen)
    return seen


def _api_routes():
    return [route for route in app.routes if isinstance(route, APIRoute)]


def _request_body_models():
    found = set()
    for route in _api_routes():
        for param in route.dependant.body_params:
            _models_in(param.field_info.annotation, found)
    return found


def _response_models():
    found = set()
    for route in _api_routes():
        if route.response_model is not None:
            _models_in(route.response_model, found)
    return found


def _subclasses(cls):
    for sub in cls.__subclasses__():
        yield sub
        yield from _subclasses(sub)


def test_every_request_body_refuses_unknown_keys():
    """Nothing reaches a write endpoint that would drop a key without a word."""
    lenient = {
        model.__name__
        for model in _request_body_models()
        if model.model_config.get("extra") != "forbid"
    }
    assert lenient == STORES_UNKNOWN_KEYS
    for name in STORES_UNKNOWN_KEYS:
        model = next(m for m in _request_body_models() if m.__name__ == name)
        assert model.model_config.get("extra") == "allow"


def test_the_names_are_unambiguous():
    """The audit below is keyed by class name, so a name may occur once."""
    names = [model.__name__ for model in _request_body_models()]
    assert len(names) == len(set(names))


def test_every_request_body_is_a_write_model():
    """The other refusals come from the same base; none is bypassed."""
    stray = {m.__name__ for m in _request_body_models() if not issubclass(m, WriteModel)}
    assert stray == set()


def test_no_read_schema_refuses_a_key():
    """A forbidding *response* model turns one stray key into a 500.

    FastAPI validates what a handler returns against the response model, and a
    handler may return a dict. Forty-odd read schemas inherit a write base
    (``Recipe(RecipeBase)``), so each opts back out with ``extra="ignore"`` --
    and so must any read schema validated in code rather than as a
    ``response_model`` (all of them are ``from_attributes``).
    """
    forbidding_responses = {
        model.__name__
        for model in _response_models()
        if model.model_config.get("extra") == "forbid"
    }
    assert forbidding_responses == set()

    bodies = _request_body_models()
    read_schemas_that_forbid = {
        sub.__name__
        for sub in _subclasses(WriteModel)
        if sub.model_config.get("from_attributes")
        and sub.model_config.get("extra") == "forbid"
        and sub not in bodies
        # A base a request body inherits from keeps the body's rule.
        and not any(issubclass(body, sub) for body in bodies)
    }
    assert read_schemas_that_forbid == set()


def test_a_request_body_is_never_a_response_model():
    """One class on both sides could not be right on both (``ChoiceBase``
    was, until #430 gave the read side its own ``Choice``)."""
    both = {m.__name__ for m in _request_body_models() & _response_models()}
    assert both == set()


# --------------------------------------------------------------------------- #
# What a strict schema does
# --------------------------------------------------------------------------- #

def test_the_issue_example_is_now_a_422_that_names_the_key(client):
    """The body from #430, word for word: ``weight_oz`` was silently dropped."""
    response = client.post(
        "/calculators/ibu",
        json={
            "alpha_acid": 12.0, "weight_g": 57.0, "boil_time_min": 60.0,
            "batch_size_l": 20.0, "gravity": 1.050, "weight_oz": 2.0,
        },
    )
    assert response.status_code == 422
    errors = response.json()["detail"]
    assert [(e["type"], e["loc"]) for e in errors] == [
        ("extra_forbidden", ["body", "weight_oz"])
    ]


def test_the_same_body_without_the_stray_key_still_computes(client):
    response = client.post(
        "/calculators/ibu",
        json={
            "alpha_acid": 12.0, "weight_g": 57.0, "boil_time_min": 60.0,
            "batch_size_l": 20.0, "gravity": 1.050,
        },
    )
    assert response.status_code == 200
    assert response.json()["ibu"] > 0


def test_a_misspelled_key_is_refused_not_ignored(client):
    """``alpha_acd``: the required field is missing *and* the typo is named."""
    response = client.post(
        "/calculators/ibu",
        json={
            "alpha_acd": 12.0, "weight_g": 57.0, "boil_time_min": 60.0,
            "batch_size_l": 20.0, "gravity": 1.050,
        },
    )
    assert response.status_code == 422
    found = {(e["type"], e["loc"][-1]) for e in response.json()["detail"]}
    assert found == {("missing", "alpha_acid"), ("extra_forbidden", "alpha_acd")}


def test_a_stray_key_in_a_nested_row_is_refused_too(client):
    """The old unit, on one hop of a schedule: the row is named, not the body."""
    response = client.post(
        "/calculators/hop-schedule",
        json={
            "batch_size_l": 20.0,
            "boil_gravity": 1.050,
            "hops": [
                {"name": "Citra", "alpha_acid": 12.0, "amount_g": 28.0,
                 "time_min": 60, "amount_oz": 1.0},
            ],
        },
    )
    assert response.status_code == 422
    assert [(e["type"], e["loc"]) for e in response.json()["detail"]] == [
        ("extra_forbidden", ["body", "hops", 0, "amount_oz"])
    ]


def test_a_stray_key_on_an_action_body_is_refused(client, sample_batch):
    """``PUT /batches/{id}/status`` with a misspelled ``notes``: nothing moves."""
    response = client.put(
        f"/batches/{sample_batch['id']}/status",
        json={"status": "brewing", "note": "typo"},
    )
    assert response.status_code == 422
    assert [(e["type"], e["loc"]) for e in response.json()["detail"]] == [
        ("extra_forbidden", ["body", "note"])
    ]
    assert client.get(f"/batches/{sample_batch['id']}").json()["status"] != "brewing"


def test_the_other_refusals_still_apply_to_a_strict_schema():
    """Strict adds a rule; it does not replace the three ``WriteModel`` has."""
    from api.endpoints.calculators import IBURequest

    body = {
        "alpha_acid": True, "weight_g": 57.0, "boil_time_min": 60.0,
        "batch_size_l": 20.0, "gravity": 1.050,
    }
    with pytest.raises(ValidationError) as refused:
        IBURequest.model_validate(body)
    assert [e["type"] for e in refused.value.errors()] == ["bool_not_number"]


# --------------------------------------------------------------------------- #
# The audit, written down
# --------------------------------------------------------------------------- #

def _strict_models():
    return {model.__name__: model for model in _request_body_models()
            if model.model_config.get("extra") == "forbid"}


# For each strict schema the app calls: the body as the page builds it, with
# the file that builds it. Values are placeholders of the right type; the keys
# are the point. A schema with no entry has no caller in the frontend (of the
# calculators that is ``CarbonationRequest`` alone since #428: the Tools tabs
# that used to compute in the browser ask the API now).
#
# The calculator bodies the Tools tabs and the brew-day screen send are not
# written out a second time here: they are the cases in
# ``tests/fixtures/calculator_contract.json``, which the frontend's own tests
# hold the pages to, appended below.
_SCHEMA_OF_CALCULATOR = {
    "/calculators/abv": "ABVRequest",
    "/calculators/ibu": "IBURequest",
    "/calculators/srm": "SRMRequest",
    "/calculators/strike-water": "StrikeWaterRequest",
    "/calculators/dilution": "DilutionRequest",
    "/calculators/yeast-starter": "YeastStarterRequest",
    "/calculators/hop-decay": "HopDecayRequest",
    "/calculators/water-chemistry": "WaterChemistryRequest",
    "/calculators/back-sweeten": "BackSweetenRequest",
}
_CALCULATOR_CONTRACT = json.loads(
    (Path(__file__).resolve().parents[1] / "fixtures" / "calculator_contract.json")
    .read_text()
)["cases"]

AS_THE_APP_SENDS_IT = [
    (_SCHEMA_OF_CALCULATOR[case["path"]], case["request"])
    for case in _CALCULATOR_CONTRACT
] + [
    # pages/tools.vue
    ("PrimingSugarRequest", {
        "volume_l": 19.0, "carbonation_level": 2.4, "temp_c": 20.0,
        "sugar_type": "table",
    }),
    # components/tools/HopScheduleOptimizer.vue
    ("HopScheduleRequest", {
        "hops": [{
            "name": "Citra", "alpha_acid": 5.0, "amount_g": 28.0,
            "time_min": 60, "type": "Bittering", "form": "Pellet",
        }],
        "batch_size_l": 20.0, "boil_gravity": 1.050,
    }),
    ("HopSubstitutionRequest", {"hop_name": "Citra", "alpha_acid": 12.0}),
    # components/batch/BatchPackagingSheet.vue
    ("CO2VolumesFromPrimingRequest", {
        "volume_l": 19.0, "sugar_g": 120.0, "temp_c": 20.0, "sugar_type": "table",
    }),
    ("CO2VolumesFromPressureRequest", {"psi": 12.0, "temp_c": 4.0}),
    ("BatchPackageRequest", {
        "packaging_date": "2026-12-01", "package_type": "keg",
        "packaged_volume_l": 18.5, "measured_og": 1.052, "measured_fg": 1.010,
        "measured_abv": 5.5, "carbonation_method": "forced",
        "target_co2_volumes": 2.4, "priming_sugar_type": None,
        "priming_sugar_g": None, "priming_temp_c": None,
        "carb_pressure_psi": 12.0, "carb_temp_c": 4.0,
        "ready_to_drink_date": "2026-12-15", "notes": None,
    }),
    # components/batch/BatchBrewVolumesSheet.vue (useBatches.updateBrewVolumes,
    # body built by composables/brewVolumes.ts): all four, and with gaps
    ("BatchUpdate", {
        "water_in_volume_l": 36.0, "pre_boil_volume_l": 29.5,
        "post_boil_volume_l": 25.5, "fermenter_volume_l": 23.0,
    }),
    ("BatchUpdate", {
        "water_in_volume_l": None, "pre_boil_volume_l": 29.5,
        "post_boil_volume_l": None, "fermenter_volume_l": None,
    }),
    # composables/useOwner.ts
    ("OwnerAssignment", {"owner_id": 2}),
    ("OwnerAssignment", {"owner_id": None}),
    # composables/useBatches.ts (reorderTasks)
    ("ReorderRequest", {"ordered_ids": [3, 1, 2]}),
    # pages/batches/[id]/index.vue, components/batch/BatchStatusUpdate.vue
    # ``today`` is added by composables/useBatches.ts (updateStatus, #604).
    ("StatusUpdateRequest", {"status": "brewing", "today": "2026-12-12"}),
    ("StatusUpdateRequest", {
        "status": "brewing", "notes": "Started at 8", "today": "2026-12-12",
    }),
    # composables/useBatches.ts (saveIngredientAmount, scale): the planning
    # card's amount boxes and its target batch size (#604)
    ("BatchIngredientAmountUpdate", {"amount": 5.2}),
    ("BatchScaleRequest", {"target_batch_size": 25}),
    # components/recipe/ScaleRecipeSheet.vue (preview and apply)
    ("RecipeScaleRequest", {"target_batch_size": 25.0}),
    # pages/recipes/[id]/index.vue (link an ingredient to a stock item)
    ("RecipeIngredientLinkUpdate", {"stock_item_id": 7}),
    # pages/inventory/count.vue, built by composables/stockCount.ts
    # (buildStockCountPayload): the bare count, and with a date and a note
    ("StockCountRequest", {
        "items": [{"stock_item_id": 7, "counted_quantity": 1.5}],
    }),
    ("StockCountRequest", {
        "items": [
            {"stock_item_id": 7, "counted_quantity": 1.5},
            {"stock_item_id": 8, "counted_quantity": 0},
        ],
        "count_date": "2026-12-08", "note": "after the clear-out",
    }),
    # components/settings/DeviceCalibration.vue
    ("CalibrationIn", {"points": [
        {"angle": 55.1, "gravity_sg": 1.050, "note": None, "taken_at": None,
         "source": "manual", "reading_id": None},
        {"gravity_sg": 1.060, "from_latest_reading": True},
        {"gravity_sg": 1.040, "angle": 40.0},
    ]}),
    ("CalibrationApplyIn", {"batch_id": 34}),
    ("CalibrationApplyIn", {}),
    # components/batch/BrewDayWorkflow.vue
    ("AlarmRelayIn", {
        "key": "boil:hop:1", "title": "Hop addition", "body": "Add Citra",
        "run": None,
    }),
    # components/settings/NotificationsCard.vue
    ("NotificationSettingsIn", {
        "enabled": True, "server_url": "https://ntfy.example.com",
        "topic": "brewery", "events": {"device_quiet": True},
        "app_url": "https://hoppybrew.example.com", "access_token": "",
    }),
    # pages/beer-styles/[id].vue
    ("FactCheckUpdate", {"status": "verified"}),
    # components/batch/FermentationReadingsTable.vue
    ("ReadingExcludeRequest", {"reading_ids": [1, 2], "excluded": True}),
    ("ReadingExcludeRequest", {
        "start": "2026-12-01T00:00:00.000Z", "end": "2026-12-02T00:00:00.000Z",
        "excluded": True, "manual_only": True,
    }),
    ("ReadingExcludeRequest", {
        "start": "2026-12-01T00:00:00.000Z", "end": "2026-12-02T00:00:00.000Z",
        "excluded": True, "device_id": 1,
    }),
    ("ReadingSelection", {"reading_ids": [1, 2]}),
    # composables/batchAnnotations.ts (hideWithNote)
    ("ReadingExcludeRequest", {
        "reading_ids": [1, 2], "excluded": True, "note_title": "Dry hop",
        "note_body": None, "note_kind": "action",
    }),
    ("ReadingExcludeRequest", {
        "start": "2026-12-01T00:00:00.000Z", "end": "2026-12-02T00:00:00.000Z",
        "device_id": 1, "excluded": True, "note_title": "Moved the fermenter",
        "note_body": "It was bumped.", "note_kind": "problem",
    }),
    # components/batch/IngredientPairingDialog.vue
    ("IngredientSourcingUpdate", {
        "ingredient_type": "hop", "ingredient_name": "Citra",
        "supplier_product_id": 12,
    }),
    ("IngredientSourcingUpdate", {
        "ingredient_type": "hop", "ingredient_name": "Citra",
        "supplier_product_id": None,
    }),
    ("AddAliasRequest", {"alias": "Citra", "set_as_preferred_label": False}),
    # ---- Audited for #430 when every body became strict ------------------ #
    # pages/batches/newBatch.vue (the form; pages/recipes/index.vue and
    # pages/recipes/[id]/index.vue post the same literal)
    ("BatchCreate", {
        "recipe_id": "12", "batch_name": "Pale Ale - Batch 1",
        "batch_number": 1, "batch_size": 20.0, "brewer": "Brewer",
        "brew_date": "2026-12-09",
    }),
    # pages/batches/[id]/index.vue duplicateBatch -> newBatch.vue: the batch
    # picked down to BatchCreate's fields (composables/writePayload.ts)
    ("BatchCreate", {
        "recipe_id": 12, "batch_name": "Pale Ale (Copy)", "batch_number": 2,
        "batch_size": 20.0, "brewer": "Brewer",
        "brew_date": "2026-12-09T10:00:00.000Z", "status": "planning",
        "equipment_id": 1, "mash_profile_id": 2, "water_profile_id": None,
        "source_water_profile_id": 3, "target_water_profile_id": 4,
        "fermentation_profile_id": 5, "yeast_calc_settings": {"cells": 200},
    }),
    # components/batch/BatchEditDialog.vue, BatchPlanningPhase.vue,
    # BatchFermentationPhase.vue, BrewDayWorkflow.vue, BatchConditioningSheet,
    # BatchTasteSheet, useBatchEquipmentSelection.ts (all PUT /batches/{id})
    ("BatchUpdate", {
        "batch_name": "Pale Ale", "brewer": "Brewer", "batch_size": 21.0,
        "brew_date": "2026-12-09",
    }),
    ("BatchUpdate", {"notes": "Mashed in at 8"}),
    ("BatchUpdate", {"batch_name": "Pale Ale", "batch_number": 3, "brewer": "B"}),
    ("BatchUpdate", {"mash_profile_id": 2}),
    ("BatchUpdate", {"source_water_profile_id": 3}),
    ("BatchUpdate", {"target_water_profile_id": 4, "water_profile_id": 4}),
    ("BatchUpdate", {"fermentation_profile_id": 5}),
    ("BatchUpdate", {"yeast_calc_settings": {"cells": 200}}),
    ("BatchUpdate", {"style_id": 7}),
    ("BatchUpdate", {"equipment_id": 1}),
    ("BatchUpdate", {"fermentation_started_at": "2026-12-09T10:00:00.000Z"}),
    ("BatchUpdate", {"brew_day_state": {"step": 3}}),
    ("BatchUpdate", {
        "conditioning_start_date": "2026-12-09", "conditioning_temp_c": 2.0,
        "planned_packaging_date": "2026-12-16", "conditioning_notes": "Cold",
    }),
    ("BatchUpdate", {
        "taste_notes": "Crisp", "taste_rating": 80, "taste_flavours": ["soapy"],
    }),
    # components/batch/FermentationTracker.vue
    ("FermentationReadingCreate", {
        "timestamp": "2026-12-09T10:00:00.000Z", "gravity": 1.050,
        "temperature": 18.0, "ph": 4.5, "pressure_bar": None, "notes": None,
        "device_id": 1,
    }),
    ("FermentationReadingUpdate", {
        "timestamp": "2026-12-09T10:00:00.000Z", "gravity": 1.050,
        "temperature": 18.0, "ph": None, "pressure_bar": None, "notes": "",
        "excluded": False,
    }),
    # composables/batchAnnotations.ts (BatchAnnotationDialog.vue payload)
    ("BatchAnnotationCreate", {
        "title": "Dry hop", "kind": "action", "body": None,
        "starts_at": "2026-12-09T10:00:00.000Z", "ends_at": None,
        "device_id": None,
    }),
    ("BatchAnnotationUpdate", {
        "title": "Dry hop", "kind": "action", "body": "Citra",
        "starts_at": "2026-12-09T10:00:00.000Z", "ends_at": None,
        "device_id": None,
    }),
    ("BatchAnnotationUpdate", {"body": "A note on a system entry"}),
    # pages/batches/[id]/index.vue, BatchTaskEditDialog.vue (tasks)
    ("TaskUpdate", {"completed_at": "2026-12-09T10:00:00.000Z"}),
    ("TaskUpdate", {"is_milestone": True, "milestone_type": "brew_day"}),
    ("TaskUpdate", {"duration_days": 3}),
    ("TaskUpdate", {"scheduled_date": "2026-12-10"}),
    ("TaskUpdate", {
        "title": "Dry hop", "scheduled_date": "2026-12-10", "duration_days": 1,
        "is_milestone": False, "milestone_type": None, "notes": "",
    }),
    ("TaskCreate", {"title": "Clean fermenter", "sort_order": 4}),
    ("TaskCreate", {
        "title": "Brew day", "is_milestone": True, "milestone_type": "brew_day",
        "scheduled_date": "2026-12-10", "duration_days": 1, "sort_order": 5,
    }),
    ("TaskCreate", {"title": "Sub-task", "parent_id": 3, "sort_order": 1}),
    # components/batch/BatchScheduleDialog.vue
    ("ScheduleItemIn", {
        "step": "brew", "scheduled_date": "2026-12-10", "completed_date": None,
        "notes": None,
    }),
    # pages/profiles/fermentation/new.vue and [id].vue
    ("FermentationProfileCreate", {
        "name": "Ale", "description": "", "is_pressurized": False,
        "is_template": False,
        "steps": [{
            "step_order": 1, "name": "Primary", "step_type": "primary",
            "temperature": 18.0, "duration_days": 7, "ramp_days": 0,
            "pressure_psi": None, "notes": None,
        }],
    }),
    ("FermentationProfileUpdate", {
        "name": "Ale", "description": "", "is_pressurized": False,
        "is_template": False,
    }),
    ("FermentationStepCreate", {
        "step_order": 2, "name": "Cold crash", "step_type": "cold_crash",
        "temperature": 2.0, "duration_days": 2, "ramp_days": 0,
    }),
    # useFermentationProfiles.updateStep: the fetched step, picked
    ("FermentationStepUpdate", {
        "step_order": 1, "name": "Primary", "step_type": "primary",
        "temperature": 18.0, "duration_days": 7, "ramp_days": 0,
        "pressure_psi": None, "notes": None,
    }),
    # pages/settings.vue (devicePayload, and the two one-field saves)
    ("DeviceCreate", {
        "name": "iSpindel", "device_type": "ispindel", "description": None,
        "batch_id": None, "configuration": {"gravity_unit": "sg"},
        "is_active": True,
    }),
    ("DeviceUpdate", {
        "name": "iSpindel", "device_type": "ispindel", "description": None,
        "batch_id": 34, "configuration": {"gravity_unit": "plato"},
        "is_active": True, "brewfather_url": None,
    }),
    ("DeviceUpdate", {"batch_id": None}),
    ("DeviceUpdate", {"is_active": False}),
    # pages/profiles/mash/newMash.vue, [id].vue; BrewDayWorkflow.vue
    ("MashProfileCreate", {
        "name": "Single infusion", "version": 1, "grain_temp": 20.0,
        "tun_temp": 20.0, "sparge_temp": 76.0, "ph": 5.4, "tun_weight": 5.0,
        "tun_specific_heat": 0.38, "notes": "", "display_grain_temp": "20 C",
        "display_tun_temp": "20 C", "display_sparge_temp": "76 C",
        "display_tun_weight": "5 kg",
    }),
    ("MashStepBase", {
        "name": "Saccharification", "type": "Infusion", "step_temp": 66.0,
        "step_time": 60, "ramp_time": 2, "description": "",
        "decoction_amt": None, "version": 1, "display_step_temp": "66 C",
    }),
    ("MashStepBase", {
        "name": "Mash out", "type": "Temperature", "step_temp": 76.0,
        "step_time": 10, "description": "",
    }),
    ("MashStepBase", {
        "name": "Rest", "type": "Temperature", "step_temp": 66.0,
        "step_time": 60, "ramp_time": 0,
    }),
    # pages/profiles/equipment/index.vue (create; edit and duplicate send the
    # row picked down to these fields); BrewDayWorkflow.vue ({heat_profile})
    ("EquipmentProfileBase", {
        "name": "Kettle 70L", "notes": "Electric", "max_volume": 70.0,
        "tun_volume": 30.0, "trub_chiller_loss": 1.3, "lauter_deadspace": 2.5,
        "top_up_water": 0.0, "top_up_kettle": 0.0, "hop_utilization": 100.0,
        "calc_boil_volume": True, "tun_weight": 5.0, "tun_specific_heat": 0.38,
        "evap_rate": 8.0, "version": "1",
    }),
    ("EquipmentProfileBase", {"heat_profile": {"ramp_c_per_min": 1.2}}),
    # pages/profiles/water.vue (create and edit)
    ("WaterProfileCreate", {
        "name": "Copenhagen", "profile_type": "source", "calcium": 100.0,
        "magnesium": 10.0, "sodium": 20.0, "chloride": 40.0, "sulfate": 50.0,
        "bicarbonate": 300.0, "ph": 7.4, "total_alkalinity": 250.0,
        "style_category": "", "notes": "",
    }),
    ("WaterProfileUpdate", {
        "name": "Copenhagen", "profile_type": "source", "calcium": 100.0,
        "magnesium": 10.0, "sodium": 20.0, "chloride": 40.0, "sulfate": 50.0,
        "bicarbonate": 300.0, "ph": 7.4, "style_category": "", "notes": "",
    }),
    # pages/beer-styles/index.vue (CSV import)
    ("BeerStyleBulkImportRequest", {
        "styles": [{
            "name": "American IPA", "style_code": "21A", "abv_min": 5.5,
            "abv_max": 7.5, "og_min": 1.056, "og_max": 1.070,
            "fg_min": 1.008, "fg_max": 1.014, "ibu_min": 40, "ibu_max": 70,
            "ebc_min": 12.0, "ebc_max": 28.0, "srm_min": 6.0, "srm_max": 14.0,
            "description": None,
        }],
        "source_name": "CSV Import",
    }),
    # pages/references/newReferences.vue; [id].vue (the row, picked)
    ("ReferenceCreate", {
        "name": "BJCP", "url": "https://www.bjcp.org", "description": "",
        "category": "Styles",
    }),
    ("ReferenceUpdate", {
        "name": "BJCP", "url": "https://www.bjcp.org", "description": "",
        "category": "Styles", "favicon_url": None,
    }),
    # pages/users.vue, pages/account.vue (composables/useUsers.ts)
    ("UserCreate", {
        "username": "brewer2", "email": "b2@example.com", "first_name": "B",
        "last_name": "Two", "role": "brewer", "password": "a-long-password-1",
    }),
    ("UserUpdate", {
        "username": "brewer2", "email": "b2@example.com", "first_name": "B",
        "last_name": "Two", "role": "viewer",
    }),
    ("UserUpdate", {"is_active": False}),
    ("UserUpdate", {"password": "a-long-password-2"}),
    ("UserUpdate", {
        "current_password": "a-long-password-1", "password": "a-long-password-2",
    }),
    # pages/inventory/manage.vue, count.vue
    ("StockItemCreate", {
        "name": "Citra", "category": "hop", "subcategory": None,
        "default_unit": "g", "reorder_point": None, "reorder_quantity": None,
        "storage_location": None, "storage_notes": None, "notes": None,
    }),
    ("StockItemCreate", {"name": "Citra", "category": "hop", "default_unit": "g"}),
    ("PurchaseTransaction", {
        "stock_item_id": 7, "quantity": 100.0, "unit": "g", "unit_cost": 0.1,
        "currency": "EUR", "supplier_id": None, "supplier_name": "Shop",
        "lot_number": None, "expiry_date": None, "manufacture_date": None,
        "order_reference": None, "transaction_date": None, "notes": None,
    }),
    ("UsageTransaction", {
        "stock_item_id": 7, "batch_id": 34, "quantity": 50.0, "unit": "g",
        "lot_number": None, "notes": None,
    }),
    ("AdjustmentTransaction", {
        "stock_item_id": 7, "new_quantity": 40.0, "unit": "g",
        "reason": "count", "location": None, "notes": None,
    }),
    # pages/inventory/shopping-list/index.vue, [id].vue, orders/[ref].vue;
    # BatchPlanningPhase.vue
    ("WantedItemCreate", {
        "product_id": None, "stock_item_id": 7, "custom_name": None,
        "category": "hop", "quantity": 100.0, "unit": "g", "reason": "low",
        "priority": "normal", "estimated_cost": None, "notes": None,
    }),
    ("WantedItemCreate", {
        "product_id": 3, "ordered_from_supplier_id": 2, "custom_name": "Citra",
        "category": "hop", "quantity": 100.0, "unit": "g", "reason": "batch",
        "priority": "high", "estimated_cost": 12.5, "notes": "For batch 34",
    }),
    ("WantedItemUpdate", {
        "quantity": 200.0, "unit": "g", "priority": "normal", "reason": "low",
        "notes": None, "estimated_cost": None,
    }),
    ("WantedItemUpdate", {"status": "ordered"}),
    ("WantedItemUpdate", {
        "ordered_from_supplier_id": 2, "tracking_number": "TRK1",
        "expected_delivery": "2026-12-12", "order_reference": "ORD-1",
        "notes": "",
    }),
    ("MarkAsOrdered", {
        "supplier_id": 2, "order_reference": "ORD-1", "order_cost": 30.0,
        "notes": None,
    }),
    ("MarkAsOrdered", {"supplier_id": 2, "order_reference": "ORD-1", "notes": None}),
    ("MarkAsShipped", {
        "tracking_number": "TRK1", "expected_delivery": "2026-12-12",
        "notes": None,
    }),
    ("MarkAsShipped", {}),
    ("ReceiveOrder", {
        "received_quantity": 100.0, "unit": "g", "unit_cost": 0.1,
        "lot_number": None, "expiry_date": None, "manufacture_date": None,
        "storage_location": "Freezer", "stock_item_name": "Citra",
        "create_stock_item": True, "notes": None,
    }),
    # components/batch/BatchPlanningPhase.vue (addMisc)
    ("InventoryMiscCreate", {
        "name": "Irish moss", "type": "Fining", "use": "Boil", "amount": 5.0,
        "time": 15, "batch_id": 34,
    }),
    # pages/suppliers.vue (useSupplierScraper.ts: create, update picked,
    # scraper config create with supplier_id, update picked, scrape)
    ("ScrapingSupplierCreate", {
        "name": "Shop", "website_url": "https://shop.example.com",
        "country_code": "DK", "currency": "DKK", "contact_email": None,
        "contact_phone": None, "notes": None, "is_active": True,
    }),
    ("ScrapingSupplierUpdate", {
        "name": "Shop", "website_url": "https://shop.example.com",
        "country_code": "DK", "currency": "DKK", "contact_email": None,
        "contact_phone": None, "notes": None, "is_active": True,
    }),
    ("ScraperConfigCreate", {
        "scraper_type": "generic", "base_url": "https://shop.example.com",
        "selectors": {"product_card": ".product-item", "specs": {}},
        "pagination_config": {"type": "numbered_pages", "max_pages": 10},
        "rate_limit_seconds": 3, "is_active": True, "notes": None,
        "supplier_id": 2,
    }),
    ("ScraperConfigUpdate", {
        "scraper_type": "generic", "base_url": "https://shop.example.com",
        "selectors": {"product_card": ".product-item"},
        "pagination_config": {"type": "numbered_pages", "max_pages": 10},
        "request_headers": None, "rate_limit_seconds": 3,
        "include_categories": None, "exclude_categories": None,
        "is_active": True, "notes": None,
    }),
    ("ScrapeRequest", {"max_pages": 5, "fetch_details": True}),
    # pages/products/new.vue, [id]/edit.vue, [id]/index.vue
    ("SupplierProductCreate", {
        "name": "Citra 100 g", "manufacturer": "Yakima", "category": "hop",
        "price": 9.5, "currency": "EUR", "package_size": "100",
        "package_unit": "g", "in_stock": True, "stock_quantity": None,
        "product_url": "https://shop.example.com/citra", "image_url": "",
        "supplier_id": 2, "match_status": "pending",
    }),
    ("SupplierProductUpdate", {
        "name": "Citra 100 g", "manufacturer": "Yakima", "category": "hop",
        "price": 9.5, "currency": "EUR", "package_size": "100",
        "package_unit": "g", "in_stock": True, "stock_quantity": None,
        "product_url": "https://shop.example.com/citra", "image_url": "",
        "product_data": {"aliases": ["Citra"]},
    }),
    ("SupplierProductUpdate", {"product_data": {"aliases": ["Citra"]}}),
    # pages/references/substitutes.vue
    ("SubstituteGroupCreate", {
        "name": "Crystal 60", "ingredient_type": "fermentable",
        "ebc_min": 110.0, "ebc_max": 130.0, "description": None,
    }),
    ("SubstituteEntryCreate", {
        "name": "Caramunich II", "manufacturer": "Weyermann",
        "ebc_value": "120", "notes": None,
    }),
    # pages/recipes/newRecipe.vue (only the boxes filled in are sent)
    ("RecipeBase", {
        "name": "Pale Ale", "type": "All Grain", "batch_size": 20.0,
        "boil_size": 25.0, "boil_time": 60, "efficiency": 72.0, "abv": 5.0,
        "og": 1.050, "fg": 1.010, "ibu": 35.0, "est_color": 8.0,
        "notes": "", "style_id": 7, "version": 1,
    }),
    # pages/recipes/[id]/index.vue, the ingredient editor
    # (composables/recipeIngredientEditor.ts): a new row of each kind
    ("RecipeFermentableBase", {
        "name": "Pale Ale Malt", "amount": 4.5, "type": "Grain", "color": 3.55,
        "yield_": 80.0, "potential": 1.037,
    }),
    ("RecipeHopBase", {
        "name": "Magnum", "amount": 20.0, "type": None, "alpha": 12.5,
        "use": "Boil", "form": "Pellet", "time": 60.0, "display_time": None,
        "display_amount": None,
    }),
    ("RecipeYeastBase", {
        "name": "US-05", "amount": 1.0, "type": "Ale", "form": "Dry",
        "attenuation": 78.0, "amount_is_weight": False,
    }),
    ("RecipeMiscBase", {
        "name": "Whirlfloc", "amount": 1.0, "type": "Fining", "use": "Boil",
        "time": 15.0, "display_time": None, "amount_is_weight": None,
        "display_amount": "1 item",
    }),
]


@pytest.mark.parametrize(
    "schema, body", AS_THE_APP_SENDS_IT, ids=[name for name, _ in AS_THE_APP_SENDS_IT]
)
def test_the_app_s_own_request_passes_the_strict_schema(schema, body):
    """Strict must not cost the brewer a page that used to save."""
    _strict_models()[schema].model_validate(body)


def test_the_audit_names_only_strict_schemas():
    assert {name for name, _ in AS_THE_APP_SENDS_IT} <= set(_strict_models())


# --------------------------------------------------------------------------- #
# The field lists the frontend picks from
# --------------------------------------------------------------------------- #

_WRITE_PAYLOAD_TS = (
    Path(__file__).resolve().parents[4]
    / "services" / "nuxt3-shadcn" / "composables" / "writePayload.ts"
)


def _frontend_field_lists():
    """``WRITE_SCHEMA_KEYS`` out of ``composables/writePayload.ts``."""
    source = _WRITE_PAYLOAD_TS.read_text()
    block = re.search(
        r"WRITE_SCHEMA_KEYS = \{(.*?)\n\} as const", source, re.DOTALL
    ).group(1)
    lists = {}
    for name, body in re.findall(r"(\w+): \[(.*?)\]", block, re.DOTALL):
        lists[name] = re.findall(r"'([a-z_0-9]+)'", body)
    return lists


@pytest.mark.skipif(
    not _WRITE_PAYLOAD_TS.exists(), reason="frontend sources not mounted"
)
def test_the_frontend_s_field_lists_match_the_schemas():
    """A page that saves a fetched row sends ``pickWriteFields(row, schema)``.

    The list it picks from has to be the schema's fields exactly: a key too
    many is a 422 (#430), a key too few is a field the page can no longer
    save -- quietly, which is the bug #430 exists to close.
    """
    lists = _frontend_field_lists()
    assert lists, "no lists found -- has writePayload.ts changed shape?"
    bodies = {model.__name__: model for model in _request_body_models()}
    for name, keys in lists.items():
        assert name in bodies, f"{name} is not a request body"
        assert len(keys) == len(set(keys)), f"{name} lists a key twice"
        assert set(keys) == set(bodies[name].model_fields), name


# --------------------------------------------------------------------------- #
# What is deliberately not strict
# --------------------------------------------------------------------------- #

def test_a_device_reading_keeps_keys_nobody_declared():
    """An iSpindel fork that adds a field is stored with it, not refused."""
    assert ISpindelReading.model_config.get("extra") == "allow"
    reading = ISpindelReading.model_validate(
        {**ISPINDEL_EXAMPLE, "firmware": "7.3.3", "vendor_field": {"a": 1}}
    )
    assert reading.__pydantic_extra__ == {"firmware": "7.3.3", "vendor_field": {"a": 1}}


def test_a_page_that_sends_back_what_it_read_is_refused_by_name(client):
    """``POST /recipes`` with ``id`` in the body: before #430 a 200 that
    dropped it; now a 422 that names it, and nothing is created."""
    before = len(client.get("/recipes").json())
    response = client.post(
        "/recipes", json={"name": "Echoed Ale", "id": 999, "not_a_recipe_field": "x"}
    )
    assert response.status_code == 422
    assert sorted(
        (e["type"], e["loc"][-1]) for e in response.json()["detail"]
    ) == [("extra_forbidden", "id"), ("extra_forbidden", "not_a_recipe_field")]
    assert len(client.get("/recipes").json()) == before


def test_a_misspelled_key_on_a_patch_changes_nothing_and_says_so(client):
    """The PATCH case from the issue: a typo was a 200 that changed nothing."""
    created = client.post("/recipes", json={"name": "Original"})
    assert created.status_code == 201, created.text
    recipe_id = created.json()["id"]
    response = client.patch(f"/recipes/{recipe_id}", json={"nmae": "Renamed"})
    assert response.status_code == 422
    assert [(e["type"], e["loc"]) for e in response.json()["detail"]] == [
        ("extra_forbidden", ["body", "nmae"])
    ]
    assert client.get(f"/recipes/{recipe_id}").json()["name"] != "Renamed"


def test_a_read_schema_still_reads_a_dict_with_more_keys():
    """The read side ignores what it does not know, as before #430."""
    from Database.Schemas.recipes import Recipe

    recipe = Recipe.model_validate({"id": 1, "name": "Stored", "column_added_later": 1})
    assert recipe.name == "Stored"
