"""The shopping list's estimate from a product's pack price (#581).

``GET /inventory/wanted`` fills ``estimated_cost`` from the linked product
when the item has none of its own. It used to be price x quantity whatever
the units, so 100 g of a 9.90 hop sold in 100 g packs showed 990.00.
"""

from decimal import Decimal
from types import SimpleNamespace

import pytest

from Database.Models.stock_ledger import WantedItem
from Database.Models.Suppliers import supplier as supplier_models
from modules.wanted_item_cost import (
    convert_units,
    estimate_wanted_cost,
    normalize_unit,
    pack_size_in,
)


def _p(price=9.90, size="100g", unit="g", value=100, **extra):
    return SimpleNamespace(
        price=price, package_size=size, package_unit=unit, package_size_value=value, **extra
    )


# --------------------------------------------------------------------------
# units and pack sizes
# --------------------------------------------------------------------------


def test_units_are_normalised_and_converted_within_a_family():
    assert normalize_unit(" Kg ") == "kg"
    assert normalize_unit("Grams") == "g"
    assert normalize_unit("litre") == "l"
    assert normalize_unit("Pieces") == "pcs"
    assert convert_units(2, "kg", "g") == 2000
    assert convert_units(500, "ml", "L") == 0.5
    assert convert_units(1, "lb", "g") == pytest.approx(453.59237)
    assert convert_units(1, "kg", "ml") is None
    assert convert_units(1, "g", "pkg") is None
    assert convert_units(3, "tsp", "tsp") == 3


@pytest.mark.parametrize(
    "product, unit, expected",
    [
        # Scraped: 25 kg stored normalised as 25000 g.
        (_p(size="25kg", unit="kg", value=25000), "kg", 25),
        (_p(size="25kg", unit="kg", value=25000), "g", 25000),
        # Added by URL: 1 kg stored as written.
        (_p(size="1kg", unit="kg", value=1), "g", 1000),
        # Litres stored as millilitres.
        (_p(size="1l", unit="l", value=1000), "ml", 1000),
        # No normalised size: read off the written one.
        (_p(size="500g", unit="g", value=None), "kg", 0.5),
        # Nothing to go on.
        (_p(size=None, unit="g", value=None), "g", None),
        (_p(size="10pcs", unit="pcs", value=None), "g", None),
        # Grams of something sold by the litre.
        (_p(size="1l", unit="l", value=1000), "g", None),
    ],
)
def test_pack_size_in_a_unit(product, unit, expected):
    got = pack_size_in(product, unit)
    if expected is None:
        assert got is None
    else:
        assert got == pytest.approx(expected)


# --------------------------------------------------------------------------
# the estimate
# --------------------------------------------------------------------------


def test_the_issue_example_is_one_pack_price_not_a_hundred():
    """9.90 for a 100 g pack, 100 g wanted: 9.90, not 990.00."""
    assert estimate_wanted_cost(_p(), 100, "g") == 9.90


@pytest.mark.parametrize(
    "product, quantity, unit, expected",
    [
        (_p(), 250, "g", 24.75),  # two and a half packs' worth
        (_p(), 0.2, "kg", 19.80),  # kg of a gram-sized pack
        (_p(price=38.50, size="25kg", unit="kg", value=25000), 5, "kg", 7.70),
        (_p(price=38.50, size="25kg", unit="kg", value=25000), 5000, "g", 7.70),
        (_p(price=2.40, size="1kg", unit="kg", value=1), 500, "g", 1.20),
        (_p(price=6.00, size="1l", unit="l", value=1000), 250, "ml", 1.50),
        # Counted in packs, pieces or not at all: that many packs.
        (_p(), 3, "pkg", 29.70),
        (_p(), 2, "pcs", 19.80),
        (_p(), 2, None, 19.80),
        (_p(price=1.20, size=None, unit="pcs", value=None), 4, "pcs", 4.80),
        # A price of 0 is an estimate of 0.
        (_p(price=0), 100, "g", 0.0),
    ],
)
def test_estimate_puts_the_quantity_in_packs(product, quantity, unit, expected):
    assert estimate_wanted_cost(product, quantity, unit) == pytest.approx(expected)


@pytest.mark.parametrize(
    "product, quantity, unit",
    [
        (_p(price=None), 100, "g"),  # no price
        (_p(size=None, value=None), 100, "g"),  # grams of an unknown pack size
        (_p(price=6.00, size="1l", unit="l", value=1000), 100, "g"),  # g vs l
        (_p(), 100, "tsp"),  # a unit nothing converts
        (_p(), None, "g"),
    ],
)
def test_no_estimate_rather_than_a_wrong_one(product, quantity, unit):
    assert estimate_wanted_cost(product, quantity, unit) is None


# --------------------------------------------------------------------------
# GET /inventory/wanted
# --------------------------------------------------------------------------


def _product(db, **fields):
    supplier = supplier_models.ScrapingSupplier(
        name="Hop Shop", website_url="https://hops.example", country_code="SK", currency="EUR"
    )
    db.add(supplier)
    db.commit()
    product = supplier_models.SupplierProduct(
        supplier_id=supplier.id,
        product_url="https://hops.example/cascade",
        name="Cascade 100g",
        category="hop",
        **fields,
    )
    db.add(product)
    db.commit()
    return product


def _estimates(client):
    resp = client.get("/inventory/wanted")
    assert resp.status_code == 200, resp.text
    return {row["custom_name"]: row["estimated_cost"] for row in resp.json()}


def test_the_list_estimates_gram_items_from_the_pack(client, db_session):
    product = _product(
        db_session,
        price=Decimal("9.90"),
        package_size="100g",
        package_unit="g",
        package_size_value=Decimal("100"),
        price_per_unit=Decimal("0.099"),
    )
    db_session.add_all(
        [
            WantedItem(custom_name="100 g", product_id=product.id, quantity=100, unit="g"),
            WantedItem(custom_name="half a kilo", product_id=product.id, quantity=0.5, unit="kg"),
            WantedItem(custom_name="two packs", product_id=product.id, quantity=2, unit="pkg"),
            WantedItem(custom_name="a litre", product_id=product.id, quantity=1, unit="l"),
            WantedItem(
                custom_name="own estimate",
                product_id=product.id,
                quantity=100,
                unit="g",
                estimated_cost=Decimal("12.00"),
            ),
        ]
    )
    db_session.commit()

    estimates = _estimates(client)

    assert float(estimates["100 g"]) == pytest.approx(9.90)
    assert float(estimates["half a kilo"]) == pytest.approx(49.50)
    assert float(estimates["two packs"]) == pytest.approx(19.80)
    assert estimates["a litre"] is None
    # A stored estimate is the item's own and is never replaced.
    assert float(estimates["own estimate"]) == pytest.approx(12.00)


def test_the_list_estimate_leaves_the_stored_row_alone(client, db_session):
    product = _product(
        db_session, price=Decimal("9.90"), package_size="100g", package_unit="g",
        package_size_value=Decimal("100"),
    )
    item = WantedItem(custom_name="Cascade", product_id=product.id, quantity=100, unit="g")
    db_session.add(item)
    db_session.commit()

    assert float(_estimates(client)["Cascade"]) == pytest.approx(9.90)
    db_session.refresh(item)
    assert item.estimated_cost is None
