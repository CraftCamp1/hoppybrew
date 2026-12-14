"""A number too large for its NUMERIC column is a 422, not a 500 (GitHub #417).

``NUMERIC(10, 2)`` holds up to 99999999.99. PostgreSQL does not clip a larger
number, it answers ``numeric field overflow`` -- a ``DataError``, which
``raise_for_db_write`` re-raises, so ``PUT /inventory/wanted/{id}`` with
``{"order_cost": 1e30}`` was an unhandled 500. T9 (#412) closed the extreme
case, a number that is infinite as a double; everything between about 1e9 and
1e308 still reached the database.

SQLite does not enforce a NUMERIC precision, so the 500 itself cannot be
reproduced in this suite. What is held down here is the thing that prevents
it: **no write schema accepts a number its column cannot hold**, with the
column read from the SQLAlchemy model rather than from a copy of the bound.

1. The sweep. For each write schema and the model it is stored in, every field
   that lands in a ``NUMERIC(p, s)`` column refuses ``10**(p - s)`` -- the
   smallest number that does not fit -- and its negative.
2. The drift guard. Every table that has a NUMERIC column is either covered by
   the sweep or named below with the reason a client cannot write to it. A new
   NUMERIC column on a new table fails here until somebody decides which.
3. The bound is the column's, not a judgement: the fields #417 lists still
   accept the largest value their column holds.
4. End to end, including the two cost columns that are filled with a product
   (quantity x unit cost) no schema ever sees.
"""

from decimal import Decimal

import pytest
from pydantic import ValidationError
from sqlalchemy import Float, Numeric

import Database.Models as models
import Database.Schemas as schemas
import Database.Schemas.fermentation_profiles as fp_schemas
import Database.Schemas.ingredient_library as library_schemas
import Database.Schemas.supplier_schemas as supplier_schemas
from database import Base
from Database.Models.stock_ledger import StockTransaction, WantedItem
from Database.Models.Suppliers import supplier as supplier_models
from Database.Schemas.stock_ledger import (
    MarkAsOrdered,
    PurchaseTransaction,
    ReceiveOrder,
    StockTransactionCreate,
    WantedItemCreate,
    WantedItemUpdate,
)
from Database.Schemas.strict_input import numeric_column_bound

# The bulk-import item names its colour fields after the scale, not the column.
BULK_IMPORT_COLUMNS = {
    "srm_min": "color_min_srm",
    "srm_max": "color_max_srm",
    "ebc_min": "color_min_ebc",
    "ebc_max": "color_max_ebc",
}

# (what a client calls, the body it validates, the model it is stored in,
#  schema field -> column where the two are named differently)
WRITE_PAIRS = [
    ("POST /inventory/transactions", StockTransactionCreate, StockTransaction, {}),
    ("POST /inventory/transactions/purchase", PurchaseTransaction, StockTransaction, {}),
    ("POST /inventory/wanted/{id}/receive", ReceiveOrder, StockTransaction, {}),
    ("POST /inventory/wanted", WantedItemCreate, WantedItem, {}),
    ("PUT /inventory/wanted/{id}", WantedItemUpdate, WantedItem, {}),
    ("POST /inventory/wanted/{id}/order", MarkAsOrdered, WantedItem, {}),
    ("POST /water-profiles", schemas.WaterProfileCreate, models.WaterProfiles, {}),
    ("PUT /water-profiles/{id}", schemas.WaterProfileUpdate, models.WaterProfiles, {}),
    (
        "POST /fermentation-profiles/{id}/steps",
        fp_schemas.FermentationStepCreate,
        models.FermentationSteps,
        {},
    ),
    (
        "PUT /fermentation-steps/{id}",
        fp_schemas.FermentationStepUpdate,
        models.FermentationSteps,
        {},
    ),
    ("POST /beer-styles", schemas.BeerStyleCreate, models.BeerStyle, {}),
    ("PUT /beer-styles/{id}", schemas.BeerStyleUpdate, models.BeerStyle, {}),
    (
        "POST /beer-styles/bulk-import",
        schemas.BeerStyleBulkImportItem,
        models.BeerStyle,
        BULK_IMPORT_COLUMNS,
    ),
    (
        "POST /supplier-products",
        supplier_schemas.SupplierProductCreate,
        supplier_models.SupplierProduct,
        {},
    ),
    (
        "PUT /supplier-products/{id}",
        supplier_schemas.SupplierProductUpdate,
        supplier_models.SupplierProduct,
        {},
    ),
    (
        "POST /supplier-products/{id}/link",
        supplier_schemas.SupplierProductLink,
        supplier_models.SupplierProduct,
        {},
    ),
    # The seven columns 0080_money_numeric moved from double precision to
    # NUMERIC (#316). Until then they had no precision to overflow.
    (
        "POST /recipes (fermentables)",
        schemas.RecipeFermentableBase,
        models.RecipeFermentable,
        {},
    ),
    (
        "POST /inventory/fermentables",
        schemas.InventoryFermentableCreate,
        models.InventoryFermentable,
        {},
    ),
    (
        "POST /api/library/fermentables",
        library_schemas.LibraryFermentableCreate,
        models.LibraryFermentable,
        {},
    ),
    (
        "PUT /api/library/fermentables/{id}",
        library_schemas.LibraryFermentableUpdate,
        models.LibraryFermentable,
        {},
    ),
    ("POST /api/library/hops", library_schemas.LibraryHopCreate, models.LibraryHop, {}),
    (
        "PUT /api/library/hops/{id}",
        library_schemas.LibraryHopUpdate,
        models.LibraryHop,
        {},
    ),
    (
        "POST /api/library/yeasts",
        library_schemas.LibraryYeastCreate,
        models.LibraryYeast,
        {},
    ),
    (
        "PUT /api/library/yeasts/{id}",
        library_schemas.LibraryYeastUpdate,
        models.LibraryYeast,
        {},
    ),
    ("POST /api/library/miscs", library_schemas.LibraryMiscCreate, models.LibraryMisc, {}),
    (
        "PUT /api/library/miscs/{id}",
        library_schemas.LibraryMiscUpdate,
        models.LibraryMisc,
        {},
    ),
    (
        "POST /api/library/price-history",
        library_schemas.PriceHistoryCreate,
        models.PriceHistory,
        {},
    ),
]

# Tables with a NUMERIC column that no request body is stored in.
NOT_WRITTEN_FROM_A_BODY = {
    # Aggregates the server computes; nothing a client sends lands here.
    "cost_analysis_summary",
    # Filled from ``SupplierProduct.price``, which the sweep covers, and from
    # the ``price`` query parameter of POST /supplier-products/{id}/price-history.
    # A query parameter is not a write schema, so the sweep cannot see it; the
    # endpoint bounds it itself and the price-history tests at the end of this
    # file hold that down.
    "product_price_history",
}


def _numeric_columns(model):
    """``{column name: (precision, scale)}`` for a model's NUMERIC columns.

    ``Float`` is a subclass of ``Numeric`` in SQLAlchemy and is left out: a
    double has no precision to overflow, and T9 already refuses the one value
    (infinity) it cannot hold.
    """
    return {
        column.name: (column.type.precision, column.type.scale or 0)
        for column in model.__table__.columns
        if isinstance(column.type, Numeric)
        and not isinstance(column.type, Float)
        and column.type.precision is not None
    }


def _bounded_fields():
    """Every ``(route, schema, field, precision, scale)`` the sweep checks."""
    cases = []
    for route, schema, model, renames in WRITE_PAIRS:
        columns = _numeric_columns(model)
        for field in schema.model_fields:
            column = renames.get(field, field)
            if column in columns:
                cases.append((route, schema, field) + columns[column])
    return cases


BOUNDED_FIELDS = _bounded_fields()


def _refused(schema, field, value):
    """Did ``schema`` refuse ``value`` *for this field*?

    A one-key payload leaves the required fields missing, so only an error
    whose ``loc`` starts at this field counts.
    """
    try:
        schema.model_validate({field: value})
    except ValidationError as exc:
        return (field,) in {error["loc"][:1] for error in exc.errors()}
    return False


def _first_overflow(precision, scale):
    """The smallest number a ``NUMERIC(precision, scale)`` cannot hold."""
    return Decimal(10) ** (precision - scale)


def _largest_storable(precision, scale):
    return Decimal(10) ** (precision - scale) - Decimal(10) ** -scale


def _ids(cases):
    return [f"{schema.__name__}.{field}" for _, schema, field, _, _ in cases]


# ---------------------------------------------------------------------------
# 1. The sweep
# ---------------------------------------------------------------------------


def test_the_sweep_is_the_size_it_was_measured_at():
    """A floor, so the sweep cannot quietly stop covering anything.

    Measured when #417 was fixed: 16 write schemas, 70 fields on NUMERIC
    columns. #316 turned the last seven float money columns into NUMERIC, one
    field in each of 11 more write schemas: 27 and 81. A lower count means a
    pair was dropped or a rename stopped matching, and every test below would
    pass without testing it.
    """
    assert len(WRITE_PAIRS) >= 27, len(WRITE_PAIRS)
    assert len(BOUNDED_FIELDS) >= 81, len(BOUNDED_FIELDS)


@pytest.mark.parametrize(
    "route,schema,field,precision,scale", BOUNDED_FIELDS, ids=_ids(BOUNDED_FIELDS)
)
def test_a_number_the_column_cannot_hold_is_refused(
    route, schema, field, precision, scale
):
    overflow = _first_overflow(precision, scale)
    for value in (overflow, -overflow, 1e30, -1e30):
        assert _refused(schema, field, value), (
            "%s: %s.%s accepts %r, but its column is NUMERIC(%d, %d) and "
            "PostgreSQL answers that with 'numeric field overflow' -- a 500. "
            "Annotate the field with numeric_column_bound(%d, %d)."
            % (route, schema.__name__, field, value, precision, scale, precision, scale)
        )


# ---------------------------------------------------------------------------
# 2. The drift guard
# ---------------------------------------------------------------------------


def test_every_table_with_a_numeric_column_is_swept_or_exempt():
    swept = {model.__table__.name for _, _, model, _ in WRITE_PAIRS}
    with_numeric = {
        mapper.class_.__table__.name
        for mapper in Base.registry.mappers
        if _numeric_columns(mapper.class_)
    }

    unaccounted = with_numeric - swept - NOT_WRITTEN_FROM_A_BODY
    assert not unaccounted, (
        "%s have a NUMERIC column but none of their write schemas is in "
        "WRITE_PAIRS, so nothing checks that a number too large for the column "
        "is refused before it reaches PostgreSQL (#417). Add the schemas, or "
        "name the table in NOT_WRITTEN_FROM_A_BODY with the reason."
        % sorted(unaccounted)
    )
    stale = (swept | NOT_WRITTEN_FROM_A_BODY) - with_numeric
    assert not stale, "%s no longer have a NUMERIC column" % sorted(stale)


def test_the_helper_states_what_the_column_holds():
    """Against literals, so the arithmetic is not checked against itself."""
    assert numeric_column_bound(10, 2).le == 99999999.99
    assert numeric_column_bound(10, 2).ge == -99999999.99
    assert numeric_column_bound(10, 4).le == 999999.9999
    assert numeric_column_bound(12, 6).le == 999999.999999
    assert numeric_column_bound(5, 2).le == 999.99
    assert numeric_column_bound(5, 3).le == 99.999
    assert numeric_column_bound(4, 2).le == 99.99
    # A floor that is somebody's decision replaces the symmetric one.
    assert numeric_column_bound(8, 2, ge=0).ge == 0
    assert numeric_column_bound(8, 2, ge=0).le == 999999.99


# ---------------------------------------------------------------------------
# 3. The bound is the column's, not a judgement
# ---------------------------------------------------------------------------

# The fields GitHub #417 lists. Its ingredient-library prices were left out
# while those columns were FLOAT, which has no precision to overflow; they are
# NUMERIC(12, 6) since #316 and close the list.
ISSUE_417_FIELDS = [
    (StockTransactionCreate, "unit_cost", True),
    (StockTransactionCreate, "total_cost", True),
    (PurchaseTransaction, "unit_cost", True),
    (ReceiveOrder, "unit_cost", True),
    (WantedItemCreate, "estimated_cost", True),
    (WantedItemUpdate, "estimated_cost", True),
    (WantedItemUpdate, "order_cost", True),
    (MarkAsOrdered, "order_cost", True),
    # Total alkalinity already refused a negative number before #417.
    (schemas.WaterProfileCreate, "total_alkalinity", False),
    (schemas.WaterProfileUpdate, "total_alkalinity", False),
    (schemas.WaterProfileCreate, "residual_alkalinity", True),
    (schemas.WaterProfileUpdate, "residual_alkalinity", True),
    (fp_schemas.FermentationStepCreate, "temperature", True),
    (fp_schemas.FermentationStepUpdate, "temperature", True),
    (fp_schemas.FermentationStepCreate, "pressure_psi", True),
    (fp_schemas.FermentationStepUpdate, "pressure_psi", True),
    (schemas.RecipeFermentableBase, "cost_per_unit", True),
    (schemas.InventoryFermentableCreate, "cost_per_unit", True),
    (library_schemas.LibraryFermentableCreate, "current_price", True),
    (library_schemas.LibraryFermentableUpdate, "current_price", True),
    (library_schemas.LibraryHopCreate, "current_price", True),
    (library_schemas.LibraryHopUpdate, "current_price", True),
    (library_schemas.LibraryYeastCreate, "current_price", True),
    (library_schemas.LibraryYeastUpdate, "current_price", True),
    (library_schemas.LibraryMiscCreate, "current_price", True),
    (library_schemas.LibraryMiscUpdate, "current_price", True),
    (library_schemas.PriceHistoryCreate, "price", True),
]


@pytest.mark.parametrize(
    "schema,field,negative_too",
    ISSUE_417_FIELDS,
    ids=[f"{schema.__name__}.{field}" for schema, field, _ in ISSUE_417_FIELDS],
)
def test_the_largest_value_the_column_holds_is_still_accepted(
    schema, field, negative_too
):
    by_field = {
        (case_schema, case_field): (precision, scale)
        for _, case_schema, case_field, precision, scale in BOUNDED_FIELDS
    }
    largest = _largest_storable(*by_field[(schema, field)])

    values = [largest, str(largest)]
    if negative_too:
        values.append(-largest)
    for value in values:
        assert not _refused(schema, field, value), (
            "%s.%s refuses %r, which its column can hold. The #417 bound is "
            "the column's capacity and nothing narrower." % (schema.__name__, field, value)
        )


def test_a_read_schema_is_not_bound_by_it():
    """The bound applies to what a client sends, never to a stored row.

    The two base classes are inherited by the response schemas, and a real
    pydantic constraint there would turn one out-of-range stored row into a
    500 for the whole list (see ``InputBound``).
    """
    from Database.Schemas.stock_ledger import StockTransactionResponse

    class Row:
        id = 1
        stock_item_id = 1
        transaction_type = "purchase"
        quantity = 1.0
        unit = "kg"
        unit_cost = Decimal("1E+30")
        total_cost = Decimal("1E+30")
        currency = "EUR"
        supplier_id = supplier_name = batch_id = None
        lot_number = expiry_date = manufacture_date = None
        order_id = order_reference = location = notes = None
        transaction_date = None
        created_at = "2026-01-01T00:00:00"
        created_by = None

    parsed = StockTransactionResponse.model_validate(Row(), from_attributes=True)
    assert parsed.total_cost == Decimal("1E+30")


# ---------------------------------------------------------------------------
# 4. End to end
# ---------------------------------------------------------------------------


def _errors_for(response, field):
    return [e for e in response.json()["detail"] if e["loc"][-1] == field]


def _wanted_item(client):
    response = client.post("/inventory/wanted", json={"custom_name": "Cascade"})
    assert response.status_code == 200, response.text
    return response.json()


def _stock_item(client):
    response = client.post(
        "/inventory/items",
        json={"name": "Pale Malt", "category": "fermentable", "default_unit": "kg"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_the_request_from_the_issue_is_a_422_on_the_field(client):
    item = _wanted_item(client)

    response = client.put(f"/inventory/wanted/{item['id']}", json={"order_cost": 1e30})

    assert response.status_code == 422, response.text
    errors = _errors_for(response, "order_cost")
    assert errors, response.text
    assert errors[0]["msg"] == "Input should be less than or equal to 99999999.99"


def test_a_cost_that_fits_is_still_saved(client):
    item = _wanted_item(client)

    response = client.put(
        f"/inventory/wanted/{item['id']}", json={"order_cost": "99999999.99"}
    )

    assert response.status_code == 200, response.text
    assert Decimal(str(response.json()["order_cost"])) == Decimal("99999999.99")


@pytest.mark.parametrize(
    "path,body,field",
    [
        ("/inventory/wanted", {"custom_name": "Hops", "estimated_cost": 1e12}, "estimated_cost"),
        (
            "/water-profiles",
            {"name": "Too hard", "residual_alkalinity": -1e9},
            "residual_alkalinity",
        ),
        ("/water-profiles", {"name": "Too hard", "total_alkalinity": 1e9}, "total_alkalinity"),
        ("/beer-styles", {"name": "Rocket fuel", "abv_max": 100}, "abv_max"),
        ("/beer-styles", {"name": "Tar", "color_max_ebc": 10000}, "color_max_ebc"),
    ],
)
def test_other_bodies_refuse_the_same_way(client, path, body, field):
    response = client.post(path, json=body)

    assert response.status_code == 422, response.text
    assert _errors_for(response, field), response.text


def test_a_fermentation_step_refuses_a_temperature_its_column_cannot_hold(client):
    response = client.post(
        "/fermentation-profiles",
        json={
            "name": "Hot",
            "steps": [{"step_order": 1, "temperature": 1000, "duration_days": 1}],
        },
    )

    assert response.status_code == 422, response.text
    assert _errors_for(response, "temperature"), response.text


@pytest.mark.parametrize(
    "path,body",
    [
        (
            "/inventory/transactions",
            {"transaction_type": "purchase", "quantity": 1e9, "unit": "kg", "unit_cost": 100},
        ),
        (
            "/inventory/transactions/purchase",
            {"quantity": 1e9, "unit": "kg", "unit_cost": 100},
        ),
    ],
)
def test_a_total_cost_that_multiplies_past_the_column_is_refused(
    client, db_session, path, body
):
    """Each number fits; their product (1e11) does not fit NUMERIC(10, 2)."""
    item = _stock_item(client)

    response = client.post(path, json={**body, "stock_item_id": item["id"]})

    assert response.status_code == 422, response.text
    assert "too large to store" in response.json()["detail"]
    assert db_session.query(StockTransaction).count() == 0


def test_receiving_an_order_refuses_a_total_cost_past_the_column(client, db_session):
    item = _wanted_item(client)

    response = client.post(
        f"/inventory/wanted/{item['id']}/receive",
        json={"received_quantity": 1e9, "unit": "g", "unit_cost": 100},
    )

    assert response.status_code == 422, response.text
    assert "too large to store" in response.json()["detail"]
    assert db_session.query(StockTransaction).count() == 0
    # Nothing was half-done: the item is still waiting, with no stock item made.
    assert db_session.get(WantedItem, item["id"]).status == "wanted"
    assert db_session.query(models.StockItem).count() == 0


def test_adding_a_product_to_the_list_refuses_an_estimate_past_the_column(
    client, db_session
):
    """``estimated_cost`` is price x quantity, and the quantity is a query parameter."""
    supplier = supplier_models.ScrapingSupplier(
        name="Bound Co", website_url="http://x", country_code="SK", currency="EUR"
    )
    db_session.add(supplier)
    db_session.flush()
    product = supplier_models.SupplierProduct(
        supplier_id=supplier.id,
        product_url="http://x/malt",
        name="Munich Malt 25 kg",
        category="fermentable",
        price=40,
        in_stock=True,
    )
    db_session.add(product)
    db_session.commit()
    path = f"/inventory/wanted/from-product/{product.id}"

    refused = client.post(path, params={"quantity": 1e9})
    assert refused.status_code == 422, refused.text
    assert "too large to store" in refused.json()["detail"]
    assert db_session.query(WantedItem).count() == 0

    stored = client.post(path, params={"quantity": 2})
    assert stored.status_code == 200, stored.text
    assert float(stored.json()["estimated_cost"]) == pytest.approx(80.0)


def test_an_ordinary_purchase_still_computes_its_total(client):
    item = _stock_item(client)

    response = client.post(
        "/inventory/transactions/purchase",
        json={"stock_item_id": item["id"], "quantity": 25, "unit": "kg", "unit_cost": "1.2"},
    )

    assert response.status_code == 200, response.text
    assert float(response.json()["total_cost"]) == pytest.approx(30.0)


# ---------------------------------------------------------------------------
# POST /supplier-products/{id}/price-history: the price is a query parameter
# ---------------------------------------------------------------------------
#
# Same overflow, different door. ``price`` went straight from the query string
# into ``product_price_history.price`` and ``supplier_products.price``, both
# NUMERIC(10, 2), so one digit too many was ``numeric field overflow`` and a
# 500. ``currency`` and ``note`` sit beside it with the same shape: VARCHAR(3)
# and VARCHAR(255), which PostgreSQL also refuses rather than truncates.


def _priced_product(db_session):
    supplier = supplier_models.ScrapingSupplier(
        name="Price Co", website_url="http://x", country_code="SK", currency="EUR"
    )
    db_session.add(supplier)
    db_session.flush()
    product = supplier_models.SupplierProduct(
        supplier_id=supplier.id,
        product_url="http://x/hops",
        name="Saaz 100 g",
        category="hop",
        price=4,
        in_stock=True,
    )
    db_session.add(product)
    db_session.commit()
    return product


def test_the_price_history_columns_are_the_size_the_endpoint_assumes():
    """The bound in the endpoint is a copy; this is what it is a copy of."""
    history = supplier_models.ProductPriceHistory.__table__.columns
    product = supplier_models.SupplierProduct.__table__.columns
    for column in (history["price"], product["price"]):
        assert (column.type.precision, column.type.scale) == (10, 2)
    assert history["currency"].type.length == 3
    assert product["currency"].type.length == 3
    assert history["note"].type.length == 255


@pytest.mark.parametrize(
    "price", ["100000000", "-100000000", "99999999.995", "1e30", "NaN", "Infinity"]
)
def test_a_price_the_column_cannot_hold_is_a_422(client, db_session, price):
    product = _priced_product(db_session)

    response = client.post(
        f"/supplier-products/{product.id}/price-history", params={"price": price}
    )

    assert response.status_code == 422, response.text
    assert _errors_for(response, "price"), response.text
    assert db_session.query(supplier_models.ProductPriceHistory).count() == 0
    db_session.refresh(product)
    assert product.price == Decimal("4")


@pytest.mark.parametrize(
    "params,field",
    [
        ({"price": "4.5", "currency": "EURO"}, "currency"),
        ({"price": "4.5", "note": "x" * 256}, "note"),
    ],
)
def test_text_too_long_for_its_price_history_column_is_a_422(
    client, db_session, params, field
):
    product = _priced_product(db_session)

    response = client.post(
        f"/supplier-products/{product.id}/price-history", params=params
    )

    assert response.status_code == 422, response.text
    assert _errors_for(response, field), response.text
    assert db_session.query(supplier_models.ProductPriceHistory).count() == 0


def test_the_largest_price_the_column_holds_is_still_recorded(client, db_session):
    product = _priced_product(db_session)

    response = client.post(
        f"/supplier-products/{product.id}/price-history",
        params={"price": "99999999.99", "currency": "CZK", "note": "x" * 255},
    )

    assert response.status_code == 200, response.text
    assert response.json()["price"] == pytest.approx(99999999.99)
    assert response.json()["currency"] == "CZK"
    db_session.refresh(product)
    assert product.price == Decimal("99999999.99")


def test_an_ordinary_price_needs_nothing_but_the_price(client, db_session):
    """The defaults are unchanged: EUR, no note."""
    product = _priced_product(db_session)

    response = client.post(
        f"/supplier-products/{product.id}/price-history", params={"price": "5.25"}
    )

    assert response.status_code == 200, response.text
    assert response.json()["price"] == pytest.approx(5.25)
    assert response.json()["currency"] == "EUR"
    assert response.json()["note"] is None
