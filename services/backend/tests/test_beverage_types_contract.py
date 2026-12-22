"""The beverage types, held to one file both sides read (docs/beverage-types.md).

A recipe and a batch say what they make in ``beverage_type``. Which types
exist, what each is called and which process steps it has are written down
twice -- here, in ``Database/enums.py`` and ``modules/beverage_types.py``, and
in the frontend's ``lib/beverageTypes.ts`` -- because each side needs them in
its own language. ``tests/fixtures/beverage_types_contract.json`` is the one
list both are held to: this file holds the backend to it, and the frontend's
``test/lib/beverageTypesContract.spec.ts`` holds the frontend to it. A type or
a step added on one side only fails on the other.
"""

import json
import typing
from pathlib import Path

import Database.Models as models
import Database.Schemas as schemas
from Database.enums import (
    BEVERAGE_TYPE_LENGTH,
    BEVERAGE_TYPES,
    DEFAULT_BEVERAGE_TYPE,
    BatchStatus,
    in_list,
)
from modules import beverage_types

_BACKEND = Path(__file__).resolve().parents[1]
_FRONTEND = _BACKEND.parent / "nuxt3-shadcn"
CONTRACT = json.loads(
    (_BACKEND / "tests" / "fixtures" / "beverage_types_contract.json").read_text()
)


def test_the_types_are_the_contract_s_in_the_same_order():
    assert list(BEVERAGE_TYPES) == [entry["key"] for entry in CONTRACT["types"]]
    assert DEFAULT_BEVERAGE_TYPE == CONTRACT["default"]
    assert DEFAULT_BEVERAGE_TYPE in BEVERAGE_TYPES


def test_every_type_has_a_definition_and_nothing_else_does():
    assert list(beverage_types.BEVERAGE_TYPE_DEFINITIONS) == list(BEVERAGE_TYPES)
    for key, definition in beverage_types.BEVERAGE_TYPE_DEFINITIONS.items():
        assert definition.key == key


def test_labels_and_steps_are_the_contract_s():
    for entry in CONTRACT["types"]:
        definition = beverage_types.definition(entry["key"])
        assert definition.label == entry["label"]
        # Whether a batch of it has an efficiency, a bitterness and a colour:
        # the pages hide what the server does not work out.
        assert definition.wort is entry["wort"]
        assert beverage_types.is_wort_based(entry["key"]) is entry["wort"]
        assert [
            {
                "key": step.key,
                "label": step.label,
                "phase": step.phase,
                "optional": step.optional,
                "wait_hours": step.wait_hours,
            }
            for step in definition.steps
        ] == entry["steps"]


def test_a_step_belongs_to_a_real_phase_and_is_named_once():
    statuses = {status.value for status in BatchStatus}
    for definition in beverage_types.BEVERAGE_TYPE_DEFINITIONS.values():
        keys = definition.step_keys
        assert len(set(keys)) == len(keys), definition.key
        for step in definition.steps:
            assert step.phase in beverage_types.STEP_PHASES
            assert step.phase in statuses


def test_no_type_means_the_default_type():
    assert beverage_types.definition(None).key == DEFAULT_BEVERAGE_TYPE
    assert beverage_types.step_keys(None) == beverage_types.step_keys("beer")
    assert beverage_types.is_beverage_type("cider")
    assert not beverage_types.is_beverage_type("sake")
    assert not beverage_types.is_beverage_type(None)


def test_the_request_literal_is_the_tuple():
    assert typing.get_args(schemas.BeverageTypeName) == BEVERAGE_TYPES


def test_the_columns_and_their_checks_come_from_the_tuple():
    for model, name in (
        (models.Recipes, "ck_recipes_beverage_type"),
        (models.Batches, "ck_batches_beverage_type"),
    ):
        column = model.__table__.c.beverage_type
        assert column.nullable is False
        assert column.type.length == BEVERAGE_TYPE_LENGTH
        assert column.default.arg == DEFAULT_BEVERAGE_TYPE
        assert column.server_default.arg == DEFAULT_BEVERAGE_TYPE
        checks = {
            constraint.name: str(constraint.sqltext)
            for constraint in model.__table__.constraints
            if getattr(constraint, "sqltext", None) is not None
        }
        assert checks[name] == in_list("beverage_type", BEVERAGE_TYPES)
    assert all(len(value) <= BEVERAGE_TYPE_LENGTH for value in BEVERAGE_TYPES)


def test_the_frontend_has_its_definition_file_and_its_half_of_this_test():
    """The other half lives in the frontend's test suite; say so if it moves."""
    assert (_FRONTEND / "lib" / "beverageTypes.ts").is_file()
    spec = _FRONTEND / "test" / "lib" / "beverageTypesContract.spec.ts"
    assert spec.is_file()
    assert "beverage_types_contract.json" in spec.read_text()
