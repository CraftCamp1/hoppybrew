"""One definition of what a write schema accepts as a number (#412, T9).

Three refusals live here, and they are here rather than copied into each of the
twenty-six modules that declare a request body because the hole each one closes
is not a field, it is a *shape*:

1. **A non-finite number.** Pydantic reads the JSON strings ``"nan"``, ``"inf"``
   and ``"1e999"`` as floats and PostgreSQL's ``double precision`` stores NaN
   and Infinity without complaint -- but Starlette's ``JSONResponse`` refuses
   them on the way out, so one such value in one column takes down every
   endpoint that serialises that row. Release 10 set ``allow_inf_nan=False`` on
   the batch schemas for exactly this; measured on ``e7d159be``, **373 numeric
   fields in 64 of the 90 models reachable from a POST/PUT/PATCH body still
   accepted one of the three**.

2. **A bool where a number belongs.** ``True`` is an ``int`` in Python and
   pydantic's lax mode coerces it, so ``{"taste_rating": true}`` was stored as
   a rating of 1 out of 100 (release 11) -- inside the CHECK
   constraint, inside the schema bounds, and indistinguishable on the card from
   a judgement somebody made. That fix was one ``field_validator`` on one
   field; **582 numeric fields in 89 models still took ``true``**, including
   ``BatchUpdate.batch_number``, where it meant batch number 1.

3. **An explicit ``null`` for a column that is ``NOT NULL`` (GitHub #412).**
   Every update endpoint applies its body with ``model_dump(exclude_unset=True)``,
   and ``exclude_unset`` *keeps* a key the caller sent as null -- so the
   ``setattr`` loop writes NULL into a ``nullable=False`` column. What came back
   was not even uniform: the endpoints that wrap the write in
   ``raise_for_db_write`` answered **409 "Request conflicts with existing
   data"**, true and useless; the ones that do not -- ``PUT /batches/{id}``
   among them -- answered an unhandled **500**. 58 field/column pairs across 23
   of the 29 update endpoints had the shape.

A column with a ``default`` is still in (3): a Python-side or server default
fires on ``INSERT``, not on an ``UPDATE`` that writes NULL.

The error carries the field in ``loc`` rather than only in the sentence, which
is what ``errorMessageFrom`` in ``useApi.ts`` renders as "Batch size: ..." --
so the message deliberately does *not* repeat the field name, or the brewer
would read it twice. Several refused fields come back in one response.

A fourth refusal applies to every body (GitHub #430):

4. **A key the schema does not declare.** Pydantic's default is to drop it, so
   a misspelled field (``alpha_acd``), a field from an older client or one
   somebody renamed and half-updated was a 200 that silently did less than it
   was asked to -- on a PATCH, a 200 that changed nothing. ``extra="forbid"``
   refuses it with pydantic's own ``extra_forbidden``, which names the key.

   It also keeps the renaming pattern of releases 7 and 16 safe when a rename
   maps onto an *optional* field: the old name is now a 422 rather than a body
   that is accepted and quietly ignored.

   Two kinds of schema opt back out, each explicitly:

   * a **read** schema that inherits a write base (``Recipe(RecipeBase)`` and
     forty-odd more, all ``from_attributes``). FastAPI validates what a handler
     returns against the response model, and a handler that returns a dict
     with one key too many must not turn a read into a 500. They set
     ``extra="ignore"``; ``test_write_schema_extra_keys.py`` fails if one
     forgets.
   * a body that **stores** what nobody declared: ``ISpindelReading``
     (``extra="allow"``), because hydrometer firmware forks add fields.

   Before this was switched on for every body, each frontend caller of each
   endpoint was read and the keys it sends were compared with the schema
   (PR for #430); ``AS_THE_APP_SENDS_IT`` in that test file writes the result
   down, so a schema that drops a field a page still sends fails there rather
   than as a 422 in the browser.
"""

import math
from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated, Any, ClassVar, FrozenSet, Optional, get_args

from pydantic import BaseModel, ConfigDict, model_validator
from pydantic_core import InitErrorDetails, PydanticCustomError, ValidationError

__all__ = [
    "WriteModel",
    "Gravity",
    "NonNegative",
    "NonNegativeInt",
    "RequiredNonNegative",
    "Percentage",
    "RequiredPercentage",
    "TemperatureC",
    "RequiredTemperatureC",
    "RequiredNonNegativeInt",
    "InputBound",
    "numeric_column_bound",
    "Ph",
    "ABSOLUTE_ZERO_C",
    "GRAVITY_MIN",
    "GRAVITY_MAX",
]


# ---------------------------------------------------------------------------
# Bounds (GitHub #317), only where the bound is beyond argument
# ---------------------------------------------------------------------------
#
# Every one of these was checked against a read-only dump of live before it was
# added, and the bounds live data *breaks* were dropped rather than forced on
# it: ``inventory`` is negative on 50 recipe-ingredient rows (what Brewfather
# exported), ``water.residual_alkalinity`` on 34, ``stock_transactions.quantity``
# on 2, and ``fermentation_steps.temperature`` goes to -2 C for a cold crash.
# So there is no non-negative bound on any of those four, and the temperature
# bound is absolute zero rather than freezing.
#
# Anything that needs a brewing judgement is deliberately absent: a maximum
# IBU, a narrower temperature window than absolute zero outside the three
# packaging/conditioning fields that already have one, pressure (negative gauge
# pressure is a vacuum, not an impossibility), and prices.

# Water freezes at 0 C and beer ferments at 18; neither is a bound anyone can
# argue about. -273.15 is.
ABSOLUTE_ZERO_C = -273.15

# A specific gravity outside this is not a reading, it is a typo or a unit
# mix-up: 0.9 is below the density of ethanol and 1.2 is denser than any wort a
# mash can produce. Live holds 1.000-1.0987 on recipes, 1.011-1.074 on batches
# and 1.0276-1.046 on malt potentials, and the widest *style* guideline in the
# seeded catalogue is 0.992-1.130 -- all inside.
GRAVITY_MIN = 0.9
GRAVITY_MAX = 1.2


@dataclass(frozen=True)
class InputBound:
    """A bound that applies on the way **in** and never on the way out.

    This is deliberately *not* ``Field(ge=..., le=...)``, and the reason is the
    bug this release exists to close rather than a style preference.

    Almost every bounded field below is declared on a ``*Base`` class that the
    **read** schema also inherits -- ``Recipe(RecipeBase)``,
    ``FermentationReading(FermentationReadingBase)``, ``RecipeHop(RecipeHopBase)``
    and a dozen more. A real pydantic constraint fires wherever the model is
    validated, and FastAPI validates the *response* against the same class. So
    a bound written as ``Field(ge=0)`` would be enforced against rows that are
    **already stored**, and one of those rows would take down every endpoint
    that serialises it:

    - `GET /recipes` is `List[Recipe]`, so a single recipe with an out-of-range
      ``og`` is a 500 for the whole recipe list;
    - `GET /batches/{id}/fermentation/readings` is the same for one reading.

    That is the exact shape the module docstring cites for NaN, and it is not
    hypothetical: two writers reach those columns without passing a write
    schema at all. ``api/endpoints/device_ingest.py`` stores
    ``sg_from(reading.gravity, unit)``, which passes a value straight through
    for any unit that is not Plato -- so an iSpindel reporting Plato on a
    device configured for SG stores 12.5. ``modules/brewfather_importer`` builds
    ``Recipes``/``RecipeHop``/``RecipeFermentable`` rows directly with
    ``_as_float``. Measured on this branch with the bound as a ``Field``: one
    stored ``gravity=12.5`` turned that batch's readings endpoint into a 500,
    and one recipe with ``og=1.3`` turned the whole recipe list into one.

    So the bound travels as **metadata pydantic ignores**, and
    :meth:`WriteModel._refuse_null_and_flag_numbers` applies it in the same
    mapping-only pass as the other two rules. A client sending a bad number is
    refused; a stored row -- whatever is in it, and however it got there -- is
    still readable. ``test_stored_values_stay_readable.py`` holds that open.

    The JSON schema still advertises the bound (see
    ``__get_pydantic_json_schema__``), so ``/docs`` and the OpenAPI document are
    unchanged by the move.
    """

    ge: Optional[float] = None
    le: Optional[float] = None

    def __get_pydantic_core_schema__(self, source, handler):
        """Add nothing. The point of this class is that it does not constrain."""
        return handler(source)

    def __get_pydantic_json_schema__(self, schema, handler):
        """But still document the bound, so the OpenAPI output is unchanged."""
        json_schema = handler(schema)
        if self.ge is not None:
            json_schema["minimum"] = self.ge
        if self.le is not None:
            json_schema["maximum"] = self.le
        return json_schema


# An amount, a weight, a volume, a duration, a count or a colour. Below zero is
# not a value, and "unfilled" is NULL rather than -1 everywhere in this schema.
NonNegative = Annotated[Optional[float], InputBound(ge=0)]
NonNegativeInt = Annotated[Optional[int], InputBound(ge=0)]
RequiredNonNegative = Annotated[float, InputBound(ge=0)]

Gravity = Annotated[Optional[float], InputBound(ge=GRAVITY_MIN, le=GRAVITY_MAX)]

# A percentage: an efficiency, an attenuation, a yield, an alpha acid, an ABV.
# ``le=100`` rather than ``lt=100`` because live holds malts at exactly 100.
Percentage = Annotated[Optional[float], InputBound(ge=0, le=100)]
RequiredPercentage = Annotated[float, InputBound(ge=0, le=100)]

TemperatureC = Annotated[Optional[float], InputBound(ge=ABSOLUTE_ZERO_C)]
RequiredTemperatureC = Annotated[float, InputBound(ge=ABSOLUTE_ZERO_C)]

# The pH scale. ``water_profiles`` already bounds its own; this is for the
# other two places that hold one.
Ph = Annotated[Optional[float], InputBound(ge=0, le=14)]

# Counts that are required rather than optional: a step order, a generation.
RequiredNonNegativeInt = Annotated[int, InputBound(ge=0)]


def numeric_column_bound(
    precision: int, scale: int, *, ge: Optional[float] = None
) -> InputBound:
    """What a ``NUMERIC(precision, scale)`` column can hold (GitHub #417).

    ``NUMERIC(10, 2)`` holds up to 99999999.99. A larger number is not a value
    PostgreSQL rounds or clips: it answers ``numeric field overflow``, a
    ``DataError``, which ``raise_for_db_write`` re-raises -- so the brewer got a
    500 for typing one digit too many into a price. This is the same refusal as
    ``number_too_large`` above, taken from the column instead of from the
    limits of a double, and like every other bound here it is a fact about the
    schema rather than a brewing judgement.

    The bound is symmetric unless ``ge`` says otherwise: nothing here decides
    whether a negative cost makes sense, only that it has to fit.

    The precision and scale are repeated from the model, because the schemas do
    not import the models. ``tests/test_endpoints/test_numeric_column_bounds.py``
    re-derives every pair from the SQLAlchemy column and fails if one drifts, or
    if a write schema gains a field on a NUMERIC column without a bound.
    """
    limit = float(Decimal(10) ** (precision - scale) - Decimal(10) ** -scale)
    return InputBound(ge=-limit if ge is None else ge, le=limit)


_NUMERIC_TYPES = (int, float, Decimal)


def _field_types(annotation: Any) -> tuple:
    """The types in ``annotation``, unwrapping ``Optional``/``Annotated``."""
    return (annotation,) + tuple(get_args(annotation))


def _is_numeric_field(annotation: Any) -> bool:
    """Is ``annotation`` a number, possibly wrapped in ``Optional``/``Annotated``?

    ``bool`` is a subclass of ``int``, so a field declared ``Optional[bool]``
    has ``bool`` in its arguments and must not be treated as a number -- a flag
    is allowed to be ``true``.
    """
    args = _field_types(annotation)
    if bool in args:
        return False
    return any(arg in _NUMERIC_TYPES for arg in args)


def _overflows_double(value: Any) -> bool:
    """Would ``value`` be ``inf`` as a double?

    Only asked of a field declared ``Decimal`` or ``int``, because those are the
    two that get here holding a finite number nothing can store.
    ``Decimal("1e999")`` is a perfectly good ``Decimal`` and pydantic's
    ``allow_inf_nan`` has nothing to say about it, but no column in this schema
    can hold it: the request reaches PostgreSQL and comes back ``numeric field
    overflow`` -- a ``DataError``, which ``raise_for_db_write`` re-raises, so
    the brewer gets a 500.

    A ``float`` field is deliberately not checked here: ``allow_inf_nan=False``
    already refuses ``"1e999"`` on one, with pydantic's own "Input should be a
    finite number", and two messages for one shape is worse than one.
    """
    try:
        return math.isinf(float(value))
    except (TypeError, ValueError, ArithmeticError):
        # Not a number at all, or a Decimal that cannot be converted. Pydantic's
        # own parsing says what is wrong with it better than this can.
        return False


def _as_number(value: Any) -> Optional[float]:
    """``value`` as a float for a bound comparison, or ``None`` if it is not one.

    ``None`` means "do not judge this": a value pydantic will refuse anyway
    (``"cold"``) gets pydantic's own type error rather than a bound error about
    a number it is not.
    """
    try:
        number = float(value)
    except (TypeError, ValueError, ArithmeticError):
        return None
    return None if math.isnan(number) or math.isinf(number) else number


def _bound_of(field) -> Optional["InputBound"]:
    """The :class:`InputBound` on a field, if it carries one."""
    for item in field.metadata:
        if isinstance(item, InputBound):
            return item
    return None


class WriteModel(BaseModel):
    """Base for a POST/PUT/PATCH request body. See the module docstring.

    Subclasses that map a declared-nullable key onto a ``NOT NULL`` column list
    it in :attr:`NOT_NULLABLE`. ``tests/test_endpoints/test_write_schema_input.py``
    re-derives those pairs from the SQLAlchemy models and fails if a set drifts,
    so a column that turns ``NOT NULL`` next year cannot quietly reopen #412.
    """

    #: ``extra="forbid"``: an undeclared key is a 422 naming it (rule 4, #430).
    model_config = ConfigDict(allow_inf_nan=False, extra="forbid")

    #: Keys that are ``Optional`` here only so a PATCH can leave them out, but
    #: that map onto a ``NOT NULL`` column: sending them as ``null`` is a 422.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset()

    @model_validator(mode="before")
    @classmethod
    def _refuse_null_and_flag_numbers(cls, data: Any) -> Any:
        """Refuse an explicit ``null`` on a NOT NULL column, and ``true`` for a number.

        ``mode="before"`` on the model rather than per field for both: by the
        time an ``int`` field's own validator runs, ``True`` is already ``1``
        and the information needed to refuse it is gone, and a missing key and
        a key sent as null are indistinguishable once the model exists.

        Only a mapping is inspected. A body validated from an ORM object
        (``from_attributes``) or already-constructed model is left alone: these
        rules are about what a *client sent*, and a read path must not start
        failing because a stored row predates them.
        """
        if not isinstance(data, dict):
            return data

        errors = []
        for name, value in data.items():
            field = cls.model_fields.get(name)
            if field is None:
                # Pydantic itself answers ``extra_forbidden`` for it (rule 4).
                continue
            if value is None:
                if name in cls.NOT_NULLABLE:
                    errors.append(
                        InitErrorDetails(
                            type=PydanticCustomError(
                                "null_not_allowed",
                                (
                                    "cannot be empty. Send a value, or leave "
                                    "the field out to keep the one that is "
                                    "already saved."
                                ),
                            ),
                            loc=(name,),
                            input=value,
                        )
                    )
                continue
            if not _is_numeric_field(field.annotation):
                continue
            if isinstance(value, bool):
                errors.append(
                    InitErrorDetails(
                        type=PydanticCustomError(
                            "bool_not_number",
                            "must be a number, not true or false.",
                        ),
                        loc=(name,),
                        input=value,
                    )
                )
            elif float not in _field_types(field.annotation) and _overflows_double(
                value
            ):
                errors.append(
                    InitErrorDetails(
                        type=PydanticCustomError(
                            "number_too_large",
                            "is too large to store. Send a finite number.",
                        ),
                        loc=(name,),
                        input=value,
                    )
                )
            else:
                errors.extend(cls._bound_errors(name, field, value))

        if errors:
            raise ValidationError.from_exception_data(cls.__name__, errors)
        return data

    @classmethod
    def _bound_errors(cls, name: str, field, value: Any) -> list:
        """The #317 bounds, applied here rather than as a pydantic constraint.

        See :class:`InputBound` for why. The wording and the error types are
        pydantic's own (``greater_than_equal`` / ``less_than_equal``, "Input
        should be greater than or equal to 0"), because a client -- and
        ``errorMessageFrom`` in ``useApi.ts`` -- should not be able to tell
        which side of this line a bound was written on.
        """
        bound = _bound_of(field)
        if bound is None:
            return []
        number = _as_number(value)
        if number is None:
            # Not a number at all. Pydantic's own type error says that better.
            return []
        errors = []
        if bound.ge is not None and number < bound.ge:
            errors.append(
                InitErrorDetails(
                    type=PydanticCustomError(
                        "greater_than_equal",
                        "Input should be greater than or equal to {limit}",
                        {"limit": bound.ge},
                    ),
                    loc=(name,),
                    input=value,
                )
            )
        if bound.le is not None and number > bound.le:
            errors.append(
                InitErrorDetails(
                    type=PydanticCustomError(
                        "less_than_equal",
                        "Input should be less than or equal to {limit}",
                        {"limit": bound.le},
                    ),
                    loc=(name,),
                    input=value,
                )
            )
        return errors
