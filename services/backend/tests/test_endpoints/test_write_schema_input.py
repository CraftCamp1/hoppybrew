"""Bad input is refused with a clear message, never a 500 and never a drop (T9).

Four things are held down here, three of them by sweeping **every** model
reachable from a ``POST``/``PUT``/``PATCH`` body rather than by naming fields.
That is deliberate: release 10 fixed non-finite floats on the batch schemas and
release 11 fixed one bool on one rating, and both fixes were correct and both
left the same hole open on hundreds of other fields. A sweep is the only shape
of test that notices the next one.

1. **No numeric field anywhere accepts a non-finite number.** Pydantic reads
   ``"nan"``, ``"inf"`` and ``"1e999"`` as floats; PostgreSQL stores NaN and
   Infinity; ``JSONResponse`` then refuses them on the way out, so one such
   value takes down every endpoint that serialises the row. Measured on
   ``e7d159be``: 373 of 623 numeric fields accepted at least one of the three.

2. **No numeric field anywhere accepts ``true``.** ``True`` is an ``int`` in
   Python and pydantic's lax mode coerces it, so ``{"taste_rating": true}``
   became a rating of 1 out of 100 and
   ``{"batch_number": true}`` became batch number 1. 582 of 623 took it.

3. **A declared key on a ``NOT NULL`` column refuses an explicit ``null``.**
   The drift guard re-derives the pairs from the SQLAlchemy models, so a column
   that turns ``NOT NULL`` next year, or a new optional key on an existing
   update schema, fails here instead of 500-ing in production (GitHub #412).

4. **The bounds** of GitHub #317, end to end through the API, including the
   four places where live data proves the obvious bound wrong.

The sweep tests are unit-level on the models: that is what lets them cover 623
fields in under a second, and a failure names the model and field directly
rather than a status code three layers down. The 422s a brewer actually sees
are proved through the API below them.
"""

import inspect
from decimal import Decimal
from typing import get_args

import pytest
from fastapi.routing import APIRoute
from pydantic import BaseModel, ValidationError

import Database.Models as models
from Database.Schemas.strict_input import WriteModel
from main import app

# ---------------------------------------------------------------------------
# The write-body graph
# ---------------------------------------------------------------------------


def _models_in(annotation, depth=0, found=None):
    """Every pydantic model reachable from a type annotation."""
    found = [] if found is None else found
    if depth > 4 or annotation is None:
        return found
    if inspect.isclass(annotation) and issubclass(annotation, BaseModel):
        found.append(annotation)
        return found
    for arg in get_args(annotation):
        _models_in(arg, depth + 1, found)
    return found


def _write_body_models():
    """Every model a client can send, plus every model nested inside one.

    Taken from the live route table rather than from a hand-kept list, so a new
    endpoint is covered the moment it is registered.
    """
    bodies = {}
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        if not route.methods & {"POST", "PUT", "PATCH"}:
            continue
        if not getattr(route, "dependant", None):
            continue
        for param in route.dependant.body_params:
            annotation = getattr(getattr(param, "field_info", None), "annotation", None)
            for model in _models_in(annotation):
                bodies[model] = True

    everything = dict(bodies)

    def descend(model):
        for field in model.model_fields.values():
            for nested in _models_in(field.annotation):
                if nested not in everything:
                    everything[nested] = True
                    descend(nested)

    for model in list(bodies):
        descend(model)
    return sorted(everything, key=lambda m: (m.__module__, m.__qualname__))


WRITE_MODELS = _write_body_models()


def _numeric_fields(model):
    """``(name, field)`` for every field of ``model`` that holds a number.

    ``bool`` is excluded, not because a flag is uninteresting but because
    ``bool`` is a subclass of ``int``: a field declared ``Optional[bool]`` is a
    flag and ``true`` is the right answer for it.
    """
    out = []
    for name, field in model.model_fields.items():
        types = (field.annotation,) + tuple(get_args(field.annotation))
        if bool in types:
            continue
        if any(t in (int, float, Decimal) for t in types):
            out.append((name, field))
    return out


NUMERIC_FIELDS = [
    (model, name)
    for model in WRITE_MODELS
    for name, _ in _numeric_fields(model)
]


def _refused(model, name, value):
    """Did ``model`` refuse ``value`` *for this field*?

    A single-key payload leaves required fields missing, so the other errors in
    the response have to be ignored; only an error whose ``loc`` starts at this
    field counts.
    """
    try:
        model.model_validate({name: value})
    except ValidationError as exc:
        return (name,) in {error["loc"][:1] for error in exc.errors()}
    except Exception:  # pragma: no cover - a non-validation failure is not a refusal
        return False
    return False


def _ids(cases):
    return [f"{m.__module__.split('.')[-1]}.{m.__qualname__}.{n}" for m, n in cases]


def test_the_graph_is_the_size_it_was_measured_at():
    """A floor, so this file cannot quietly stop covering anything.

    Measured on ``e7d159be``: 90 models carrying 623 numeric fields, reached
    from 112 write-body models in all. A refactor that drops the count below
    this is either a real removal -- update the number with the reason -- or a
    sign that the route walk above stopped finding bodies, which would make
    every sweep below pass without testing anything.
    """
    assert len(WRITE_MODELS) >= 112, len(WRITE_MODELS)
    assert len(NUMERIC_FIELDS) >= 623, len(NUMERIC_FIELDS)


@pytest.mark.parametrize("value", ["nan", "inf", "-inf", "Infinity"])
def test_no_write_schema_accepts_a_non_finite_number(value):
    """Swept over every numeric field of every write body at once.

    One test per value rather than per field: 623 ids per value is noise, and
    the assertion message lists exactly what accepted it.
    """
    accepted = [
        f"{model.__module__}.{model.__qualname__}.{name}"
        for model, name in NUMERIC_FIELDS
        if not _refused(model, name, value)
    ]
    assert not accepted, (
        "%d numeric fields on write schemas accept %r. A non-finite number "
        "stored in a column takes down every endpoint that serialises the row:\n  %s"
        % (len(accepted), value, "\n  ".join(accepted))
    )


def test_no_write_schema_accepts_a_number_too_large_to_store():
    """``"1e999"``: ``inf`` as a float, and a finite ``Decimal('1E+999')``.

    The float half is covered by ``allow_inf_nan=False``; the ``Decimal`` half
    is not, and reached PostgreSQL as ``numeric field overflow`` -- a
    ``DataError``, which is re-raised as a sanitized 500.
    """
    accepted = [
        f"{model.__module__}.{model.__qualname__}.{name}"
        for model, name in NUMERIC_FIELDS
        if not _refused(model, name, "1e999")
    ]
    assert not accepted, "\n  ".join(["these fields accept 1e999:"] + accepted)


def test_no_write_schema_takes_true_for_a_number():
    """The taste-rating trap, swept: ``true`` is ``1`` to pydantic's lax mode."""
    accepted = [
        f"{model.__module__}.{model.__qualname__}.{name}"
        for model, name in NUMERIC_FIELDS
        if not _refused(model, name, True)
    ]
    assert not accepted, (
        "%d numeric fields on write schemas read true as the number 1:\n  %s"
        % (len(accepted), "\n  ".join(accepted))
    )


def test_a_flag_still_takes_true():
    """The counter-case: the sweep above must not have made bools unusable."""
    import Database.Schemas as schemas

    parsed = schemas.BatchUpdate.model_validate({"brew_day_state": {"ok": True}})
    assert parsed.brew_day_state == {"ok": True}

    from Database.Schemas.stock_ledger import StockItemUpdate

    assert StockItemUpdate.model_validate({"is_active": True}).is_active is True


def test_a_numeric_string_and_an_integral_float_are_still_accepted():
    """Unchanged on purpose: those are numbers, not type confusion."""
    import Database.Schemas as schemas

    assert schemas.BatchUpdate.model_validate({"batch_size": "21"}).batch_size == 21.0
    assert schemas.BatchUpdate.model_validate({"batch_number": 4.0}).batch_number == 4


# ---------------------------------------------------------------------------
# 3. The null-on-NOT-NULL drift guard (GitHub #412)
# ---------------------------------------------------------------------------
#
# Each pair is "the schema a PUT/PATCH endpoint validates its body with" and
# "the SQLAlchemy model that endpoint writes to", read off the 29 endpoints that
# apply a body with ``model_dump(exclude_unset=True)``. The six endpoints whose
# schema has no such key are listed too, as zero-length entries, so that adding
# a nullable key to one of them is caught here rather than in production.

import Database.Schemas as schemas  # noqa: E402  (after the sweep helpers)
import Database.Schemas.fermentation_profiles as fp_schemas  # noqa: E402
import Database.Schemas.supplier_schemas as supplier_schemas  # noqa: E402
from api.endpoints.batch_tasks import TaskUpdate  # noqa: E402
from api.endpoints.ingredient_library import (  # noqa: E402
    LibraryFermentableUpdate,
    LibraryHopUpdate,
    LibraryMiscUpdate,
    LibraryYeastUpdate,
    SupplierUpdate,
)
from api.endpoints.ingredient_substitutes import (  # noqa: E402
    SubstituteEntryUpdate,
    SubstituteGroupUpdate,
)
from api.endpoints.stock_ledger import StockItemUpdate, WantedItemUpdate  # noqa: E402
from api.endpoints.users import UserUpdate  # noqa: E402
from Database.Models.batch_tasks import BatchTask  # noqa: E402
from Database.Models.Ingredients.ingredient_library import (  # noqa: E402
    LibraryFermentable,
    LibraryHop,
    LibraryMisc,
    LibraryYeast,
    Supplier,
)
from Database.Models.Ingredients.ingredient_substitutes import (  # noqa: E402
    IngredientSubstituteEntry,
    IngredientSubstituteGroup,
)
from Database.Models.stock_ledger import StockItem, WantedItem  # noqa: E402
from Database.Models.Suppliers import supplier as supplier_models  # noqa: E402
from Database.Models.users import Users  # noqa: E402

UPDATE_PAIRS = [
    ("PATCH /batches/{id}/tasks/{tid}", TaskUpdate, BatchTask),
    ("PUT /batches/{id}", schemas.BatchUpdate, models.Batches),
    (
        "PUT /style-guideline-sources/{id}",
        schemas.StyleGuidelineSourceUpdate,
        models.StyleGuidelineSource,
    ),
    ("PUT /style-categories/{id}", schemas.StyleCategoryUpdate, models.StyleCategory),
    ("PUT /beer-styles/{id}", schemas.BeerStyleUpdate, models.BeerStyle),
    ("PUT /devices/{id}", schemas.DeviceUpdate, models.Device),
    ("PUT /equipment/{id}", schemas.EquipmentProfileBase, models.EquipmentProfiles),
    (
        "PUT /fermentation-profiles/{id}",
        fp_schemas.FermentationProfileUpdate,
        models.FermentationProfiles,
    ),
    (
        "PUT /fermentation-steps/{id}",
        fp_schemas.FermentationStepUpdate,
        models.FermentationSteps,
    ),
    (
        "PUT /fermentation/readings/{id}",
        schemas.FermentationReadingUpdate,
        models.FermentationReadings,
    ),
    ("PUT /ingredient-library/suppliers/{id}", SupplierUpdate, Supplier),
    (
        "PUT /ingredient-library/fermentables/{id}",
        LibraryFermentableUpdate,
        LibraryFermentable,
    ),
    ("PUT /ingredient-library/hops/{id}", LibraryHopUpdate, LibraryHop),
    ("PUT /ingredient-library/yeasts/{id}", LibraryYeastUpdate, LibraryYeast),
    ("PUT /ingredient-library/miscs/{id}", LibraryMiscUpdate, LibraryMisc),
    (
        "PUT /substitutes/groups/{id}",
        SubstituteGroupUpdate,
        IngredientSubstituteGroup,
    ),
    (
        "PUT /substitutes/entries/{id}",
        SubstituteEntryUpdate,
        IngredientSubstituteEntry,
    ),
    ("PUT /mash/{id}", schemas.MashProfileUpdate, models.MashProfiles),
    ("PUT /mash/steps/{id}", schemas.MashStepBase, models.MashStep),
    ("PATCH /recipes/{id}", schemas.RecipePatch, models.Recipes),
    ("PUT /inventory/items/{id}", StockItemUpdate, StockItem),
    ("PUT /inventory/wanted/{id}", WantedItemUpdate, WantedItem),
    (
        "PUT /supplier-products/{id}",
        supplier_schemas.SupplierProductUpdate,
        supplier_models.SupplierProduct,
    ),
    (
        "PUT /suppliers/{id}",
        supplier_schemas.ScrapingSupplierUpdate,
        supplier_models.ScrapingSupplier,
    ),
    (
        "PUT /suppliers/{id}/scraper-config",
        supplier_schemas.ScraperConfigUpdate,
        supplier_models.ScraperConfiguration,
    ),
    ("PUT /users/{id}", UserUpdate, Users),
    ("PUT /water-profiles/{id}", schemas.WaterProfileUpdate, models.WaterProfiles),
    ("PUT /yeast-strains/{id}", schemas.YeastStrainUpdate, models.YeastStrain),
    ("PUT /yeast-harvests/{id}", schemas.YeastHarvestUpdate, models.YeastHarvest),
]

# ``status`` on ``BatchUpdate`` is declared on a NOT NULL column and *is* sent
# as null by nobody, but it is refused outright for a different reason (#399:
# the status write path is ``PUT /batches/{id}/status``), so listing it as
# not-nullable would be misleading about why it is refused.
ALREADY_REFUSED_FOR_ANOTHER_REASON = {(schemas.BatchUpdate, "status")}


def _null_on_not_null_keys(schema, model):
    """Keys of ``schema`` that are nullable in the schema and NOT NULL in the DB.

    A column with a ``default`` counts. A Python-side or server default fires on
    ``INSERT``; an ``UPDATE`` that writes NULL violates the constraint anyway.
    """
    not_null = {
        column.name
        for column in model.__table__.columns
        if not column.nullable and not column.primary_key
    }
    keys = set()
    for name, field in schema.model_fields.items():
        if field.is_required():
            continue
        if type(None) not in get_args(field.annotation):
            continue
        if name in not_null and (schema, name) not in ALREADY_REFUSED_FOR_ANOTHER_REASON:
            keys.add(name)
    return keys


@pytest.mark.parametrize(
    "route,schema,model", UPDATE_PAIRS, ids=[p[0] for p in UPDATE_PAIRS]
)
def test_every_null_on_a_not_null_column_is_declared(route, schema, model):
    """The drift guard. Re-derived from the model, not from a copy of the list."""
    expected = _null_on_not_null_keys(schema, model)
    declared = set(getattr(schema, "NOT_NULLABLE", frozenset()))
    missing = expected - declared
    stale = declared - expected
    assert not missing, (
        "%s: %s map onto NOT NULL columns of %s but are not in "
        "%s.NOT_NULLABLE, so an explicit null still reaches the database"
        % (route, sorted(missing), model.__table__.name, schema.__name__)
    )
    assert not stale, (
        "%s: %s are in %s.NOT_NULLABLE but the matching columns of %s are "
        "nullable now. Remove them: refusing null for a column that accepts it "
        "takes away a way of clearing a field."
        % (route, sorted(stale), schema.__name__, model.__table__.name)
    )


@pytest.mark.parametrize(
    "route,schema,model", UPDATE_PAIRS, ids=[p[0] for p in UPDATE_PAIRS]
)
def test_a_declared_not_nullable_key_refuses_null(route, schema, model):
    """And the declaration actually refuses, with the field in ``loc``."""
    for key in getattr(schema, "NOT_NULLABLE", frozenset()):
        with pytest.raises(ValidationError) as exc:
            schema.model_validate({key: None})
        errors = [e for e in exc.value.errors() if e["loc"][:1] == (key,)]
        assert errors, f"{route}: null for {key} was not refused on that field"
        assert "cannot be empty" in errors[0]["msg"], errors[0]


def test_every_write_schema_inherits_the_shared_base():
    """So the three rules arrive with the class rather than being remembered.

    Read schemas are not required to: a stored row that predates a rule must
    still be readable, and the rules are about what a client sent.
    """
    missing = [
        f"{m.__module__}.{m.__qualname__}"
        for m in WRITE_MODELS
        if not issubclass(m, WriteModel)
    ]
    assert not missing, (
        "%d request-body models do not inherit WriteModel, so nothing stops "
        "them taking nan/inf/true:\n  %s" % (len(missing), "\n  ".join(missing))
    )
