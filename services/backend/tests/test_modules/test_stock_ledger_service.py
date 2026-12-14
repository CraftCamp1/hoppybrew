"""The stock ledger service, called directly: no ``TestClient``, no HTTP (#305).

``tests/test_endpoints/test_stock_ledger.py``, ``test_stock_count.py`` and the
other ``/inventory`` endpoint tests prove the routes still answer the same;
these pin the service functions themselves, including the detail text each
refusal carries and where the stock count leaves its commit.
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

import Database.Models as models
from Database.Models.stock_ledger import StockItem, StockTransaction, WantedItem
from Database.Models.Suppliers import supplier as supplier_models
from Database.Schemas.stock_ledger import (
    AdjustmentTransaction,
    MarkAsOrdered,
    MarkAsShipped,
    PurchaseTransaction,
    ReceiveOrder,
    StockCountRequest,
    StockTransactionCreate,
    UsageTransaction,
    WantedItemUpdate,
)
from Database.timestamps import utc_now
from modules import stock_ledger_service
from modules.stock_ledger_service import (
    BatchNotFound,
    CostTooLarge,
    CountDateInFuture,
    CountedItemsInactive,
    CountedItemsNotFound,
    NoAdjustmentNeeded,
    ProductNotFound,
    StockItemExistsForProduct,
    StockItemNotFound,
    StockItemUndetermined,
    WantedItemNamesNothing,
    WantedItemNotFound,
)


def _item(db, name="Pale Malt", unit="kg", is_active=True, **fields):
    item = StockItem(
        name=name, category="fermentable", default_unit=unit, is_active=is_active, **fields
    )
    db.add(item)
    db.commit()
    return item


def _tx(db, item, quantity, transaction_type="purchase", unit_cost=None, when=None, **fields):
    tx = StockTransaction(
        stock_item_id=item.id,
        transaction_type=transaction_type,
        quantity=quantity,
        unit=item.default_unit,
        unit_cost=unit_cost,
        total_cost=(Decimal(str(unit_cost)) * Decimal(str(quantity)) if unit_cost else None),
        transaction_date=when or utc_now(),
        **fields,
    )
    db.add(tx)
    db.commit()
    return tx


def _product(db, name="Maris Otter", category="malt", price=None):
    supplier = supplier_models.ScrapingSupplier(
        name=f"{name} Shop",
        website_url=f"https://{name.lower().replace(' ', '-')}.example",
        country_code="SK",
        currency="EUR",
    )
    db.add(supplier)
    db.commit()
    product = supplier_models.SupplierProduct(
        supplier_id=supplier.id,
        product_url=f"https://shop.example/{name.lower().replace(' ', '-')}",
        name=name,
        category=category,
        price=price,
    )
    db.add(product)
    db.commit()
    return product


def _transactions(db, item_id):
    db.expire_all()
    return (
        db.query(StockTransaction)
        .filter(StockTransaction.stock_item_id == item_id)
        .order_by(StockTransaction.id)
        .all()
    )


# --------------------------------------------------------------------------
# helpers: cost bound, money, balances
# --------------------------------------------------------------------------


def test_storable_cost_refuses_what_numeric_10_2_cannot_hold():
    assert stock_ledger_service._storable_cost(12.5) == 12.5
    with pytest.raises(CostTooLarge) as caught:
        stock_ledger_service._storable_cost(1e9)
    assert caught.value.detail == (
        "Quantity times unit cost is too large to store. Check both numbers."
    )
    with pytest.raises(CostTooLarge):
        stock_ledger_service._storable_cost(float("nan"))


def test_money_and_share_add_decimals_not_floats():
    total = stock_ledger_service._money(Decimal("0.1")) + stock_ledger_service._money(0.2)
    assert total == Decimal("0.3")
    assert stock_ledger_service._money(None) == Decimal(0)
    assert stock_ledger_service._share(Decimal(1), Decimal(4)) == 25.0
    assert stock_ledger_service._share(Decimal(1), Decimal(0)) == 0


def test_balances_one_item_and_many_agree(db_session):
    malt = _item(db_session)
    hops = _item(db_session, name="Cascade", unit="g")
    _tx(db_session, malt, 5.0, unit_cost=2.0)
    _tx(db_session, malt, -1.5, transaction_type="use")
    empty = _item(db_session, name="Nothing Yet")

    single = stock_ledger_service.get_stock_balance(db_session, malt.id)
    many = stock_ledger_service.get_stock_balances(
        db_session, [malt.id, hops.id, empty.id]
    )

    assert single["current_stock"] == 3.5
    assert many[malt.id] == single
    # Items with no transactions are absent; callers use _EMPTY_BALANCE.
    assert hops.id not in many and empty.id not in many
    assert stock_ledger_service.get_stock_balances(db_session, []) == {}


def test_enrich_marks_low_stock_against_the_reorder_point(db_session):
    item = _item(db_session, reorder_point=2.0)
    _tx(db_session, item, 2.0)

    enriched = stock_ledger_service.enrich_stock_item(db_session, item)

    assert enriched["current_stock"] == 2.0
    assert enriched["current_stock_unit"] == "kg"
    assert enriched["is_low_stock"] is True


# --------------------------------------------------------------------------
# stock items
# --------------------------------------------------------------------------


def test_missing_stock_item_is_one_refusal_everywhere(db_session):
    for call in (
        lambda: stock_ledger_service.get_stock_item(db_session, 999),
        lambda: stock_ledger_service.update_stock_item(
            db_session, 999, SimpleNamespace(model_dump=lambda **_: {})
        ),
        lambda: stock_ledger_service.delete_stock_item(db_session, 999),
        lambda: stock_ledger_service.item_cost_history(db_session, 999),
    ):
        with pytest.raises(StockItemNotFound) as caught:
            call()
        assert caught.value.detail == "Inventory item not found"


def test_list_low_stock_only_filters_before_the_page_is_cut(db_session):
    for index in range(3):
        _tx(db_session, _item(db_session, name=f"A{index}", reorder_point=1.0), 5.0)
    low = _item(db_session, name="Z Low", reorder_point=1.0)

    page = stock_ledger_service.list_stock_items(
        db_session, low_stock_only=True, limit=1
    )

    assert [row["name"] for row in page] == [low.name]


def test_item_from_product_maps_malt_to_fermentable_in_kg_once(db_session):
    product = _product(db_session)

    item = stock_ledger_service.create_stock_item_from_product(db_session, product.id)

    assert (item.category, item.default_unit) == ("fermentable", "kg")
    assert item.preferred_supplier_id == product.supplier_id
    with pytest.raises(StockItemExistsForProduct) as caught:
        stock_ledger_service.create_stock_item_from_product(db_session, product.id)
    assert caught.value.detail == "Inventory item already exists for this product"
    with pytest.raises(ProductNotFound) as caught:
        stock_ledger_service.create_stock_item_from_product(db_session, 999)
    assert caught.value.detail == "Product not found"


# --------------------------------------------------------------------------
# transactions
# --------------------------------------------------------------------------


def test_purchase_is_positive_and_priced(db_session):
    item = _item(db_session)
    purchase = PurchaseTransaction(
        stock_item_id=item.id, quantity=-4.0, unit="kg", unit_cost=2.5
    )

    tx = stock_ledger_service.record_purchase(db_session, purchase)

    assert tx.transaction_type == "purchase"
    assert tx.quantity == 4.0
    assert float(tx.total_cost) == 10.0


def test_usage_is_negative_and_checks_a_named_batch(db_session):
    item = _item(db_session)

    tx = stock_ledger_service.record_usage(
        db_session, UsageTransaction(stock_item_id=item.id, quantity=1.5, unit="kg")
    )
    assert tx.quantity == -1.5 and tx.batch_id is None

    with pytest.raises(BatchNotFound) as caught:
        stock_ledger_service.record_usage(
            db_session,
            UsageTransaction(stock_item_id=item.id, quantity=1, unit="kg", batch_id=999),
        )
    assert caught.value.detail == "Batch not found"


def test_adjustment_writes_the_delta_or_refuses_a_no_op(db_session):
    item = _item(db_session)
    _tx(db_session, item, 5.0)

    tx = stock_ledger_service.record_adjustment(
        db_session,
        AdjustmentTransaction(
            stock_item_id=item.id, new_quantity=3.0, unit="kg", reason="spill"
        ),
    )
    assert (tx.transaction_type, tx.quantity) == ("adjust_down", -2.0)

    with pytest.raises(NoAdjustmentNeeded) as caught:
        stock_ledger_service.record_adjustment(
            db_session,
            AdjustmentTransaction(
                stock_item_id=item.id, new_quantity=3.0, unit="kg", reason="again"
            ),
        )
    assert caught.value.detail == "No adjustment needed - quantity matches"


# --------------------------------------------------------------------------
# stock count
# --------------------------------------------------------------------------


def test_count_moment_refuses_beyond_tomorrow_and_dates_a_past_count():
    with pytest.raises(CountDateInFuture) as caught:
        stock_ledger_service.stock_count_moment(date.today() + timedelta(days=2))
    assert caught.value.detail == "The count date cannot be in the future."

    past = date.today() - timedelta(days=3)
    count_date, counted_at = stock_ledger_service.stock_count_moment(past)
    assert count_date == past and counted_at.date() == past

    count_date, _ = stock_ledger_service.stock_count_moment(None)
    assert count_date == date.today()


def _count(lines, **fields):
    return StockCountRequest(
        items=[
            {"stock_item_id": item_id, "counted_quantity": quantity}
            for item_id, quantity in lines
        ],
        **fields,
    )


def test_stage_count_adjusts_only_what_differs_and_does_not_commit(db_session):
    short = _item(db_session, name="Short")
    exact = _item(db_session, name="Exact")
    _tx(db_session, short, 2.2)
    _tx(db_session, short, -1.2, transaction_type="use")
    _tx(db_session, exact, 4.0)
    count_date, counted_at = stock_ledger_service.stock_count_moment(None)

    results = stock_ledger_service.stage_stock_count(
        db_session,
        _count([(short.id, 3), (exact.id, 4)], note="shelf B"),
        count_date,
        counted_at,
        SimpleNamespace(username="alice"),
    )

    by_name = {row["name"]: row for row in results}
    assert by_name["Short"]["difference"] == 2.0
    assert by_name["Short"]["transaction_type"] == "adjust_up"
    assert by_name["Short"]["transaction_id"] is not None  # flushed
    assert by_name["Exact"]["transaction_id"] is None
    staged = db_session.get(StockTransaction, by_name["Short"]["transaction_id"])
    assert staged.created_by == "alice"
    assert staged.notes.endswith(". shelf B")
    assert "counted 3 kg, ledger said 1 kg" in staged.notes

    summary = stock_ledger_service.stock_count_summary(count_date, results)
    assert (summary["counted"], summary["adjusted"], summary["unchanged"]) == (2, 1, 1)

    # Not committed: the router's rollback takes the whole count back.
    db_session.rollback()
    assert [t.transaction_type for t in _transactions(db_session, short.id)] == [
        "purchase",
        "use",
    ]


def test_stage_count_refuses_unknown_then_inactive_items(db_session):
    retired = _item(db_session, name="Retired", is_active=False)
    count_date, counted_at = stock_ledger_service.stock_count_moment(None)

    with pytest.raises(CountedItemsNotFound) as caught:
        stock_ledger_service.stage_stock_count(
            db_session, _count([(retired.id, 1), (998, 1), (999, 1)]),
            count_date, counted_at, None,
        )
    assert caught.value.detail == "Stock item not found: id 998, 999. Nothing was saved."

    with pytest.raises(CountedItemsInactive) as caught:
        stock_ledger_service.stage_stock_count(
            db_session, _count([(retired.id, 1)]), count_date, counted_at, None
        )
    assert caught.value.detail == (
        "Inactive stock items cannot be counted: Retired. Nothing was saved."
    )
    db_session.rollback()


# --------------------------------------------------------------------------
# shopping list
# --------------------------------------------------------------------------


def test_wanted_query_hides_received_and_orders_by_priority(db_session):
    db_session.add_all(
        [
            WantedItem(custom_name="Later", priority="low", quantity=1),
            WantedItem(custom_name="Now", priority="urgent", quantity=1),
            WantedItem(custom_name="Done", priority="urgent", quantity=1, status="received"),
        ]
    )
    db_session.commit()

    rows = stock_ledger_service.enrich_wanted_items(
        stock_ledger_service.wanted_items_query(db_session).all()
    )

    assert [row["custom_name"] for row in rows] == ["Now", "Later"]


def test_wanted_from_product_estimates_the_cost(db_session):
    product = _product(db_session, price=Decimal("3.50"))

    wanted = stock_ledger_service.add_product_to_shopping_list(
        db_session, product.id, quantity=2
    )

    assert float(wanted.estimated_cost) == 7.0
    assert wanted.ordered_from_supplier_id == product.supplier_id
    with pytest.raises(ProductNotFound):
        stock_ledger_service.add_product_to_shopping_list(db_session, 999)


def test_update_wanted_refuses_a_row_that_names_nothing(db_session):
    wanted = WantedItem(custom_name="Gypsum", quantity=1)
    db_session.add(wanted)
    db_session.commit()

    with pytest.raises(WantedItemNamesNothing):
        stock_ledger_service.update_wanted_item(
            db_session, wanted.id, WantedItemUpdate(custom_name=None)
        )
    with pytest.raises(WantedItemNotFound) as caught:
        stock_ledger_service.update_wanted_item(
            db_session, 999, WantedItemUpdate(quantity=2)
        )
    assert caught.value.detail == "Wanted item not found"


def test_receive_creates_the_stock_item_and_the_purchase(db_session):
    wanted = WantedItem(custom_name="Gypsum", category="misc", quantity=1, status="shipped")
    db_session.add(wanted)
    db_session.commit()

    result = stock_ledger_service.receive_order(
        db_session,
        wanted.id,
        ReceiveOrder(received_quantity=500, unit="g", unit_cost=0.01),
    )

    item = db_session.get(StockItem, result["stock_item_id"])
    assert (item.name, item.category, item.default_unit) == ("Gypsum", "misc", "g")
    (purchase,) = _transactions(db_session, item.id)
    assert purchase.quantity == 500 and purchase.order_id == wanted.id
    db_session.refresh(wanted)
    assert wanted.status == "received"


def test_receive_without_a_stock_item_to_use_or_make_refuses(db_session):
    wanted = WantedItem(custom_name="Gypsum", quantity=1)
    db_session.add(wanted)
    db_session.commit()

    with pytest.raises(StockItemUndetermined):
        stock_ledger_service.receive_order(
            db_session,
            wanted.id,
            ReceiveOrder(
                received_quantity=1, unit="g", unit_cost=1, create_stock_item=False
            ),
        )


# --------------------------------------------------------------------------
# dashboard and reports
# --------------------------------------------------------------------------


def test_dashboard_values_stock_at_average_purchase_cost(db_session):
    item = _item(db_session, reorder_point=10.0)
    _tx(db_session, item, 4.0, unit_cost=2.5)

    dashboard = stock_ledger_service.inventory_dashboard(db_session)

    assert dashboard["total_items"] == 1
    assert dashboard["total_value"] == 10.0
    assert dashboard["low_stock_count"] == 1
    assert dashboard["category_breakdown"]["fermentable"]["count"] == 1
    assert dashboard["recent_purchases"][0]["stock_item_name"] == "Pale Malt"


def test_cost_analysis_includes_today_and_sums_decimals(db_session):
    item = _item(db_session)
    _tx(db_session, item, 1, unit_cost=0.1, supplier_name="A")
    _tx(db_session, item, 1, unit_cost=0.2, supplier_name="A")

    report = stock_ledger_service.cost_analysis(db_session)

    assert report["total_purchases"] == 0.3
    assert report["by_supplier"] == [
        {"supplier_name": "A", "total_cost": 0.3, "percentage": 100.0, "order_count": 2}
    ]
    assert report["average_cost_per_batch"] is None


def test_item_cost_history_reports_min_max_and_average(db_session):
    item = _item(db_session)
    _tx(db_session, item, 1, unit_cost=2.0, when=datetime(2026, 1, 1, tzinfo=timezone.utc))
    _tx(db_session, item, 1, unit_cost=4.0, when=datetime(2026, 2, 1, tzinfo=timezone.utc))

    history = stock_ledger_service.item_cost_history(db_session, item.id)

    assert history["purchase_count"] == 2
    assert (history["min_cost"], history["max_cost"], history["average_cost"]) == (
        2.0,
        4.0,
        3.0,
    )
    assert [row["unit_cost"] for row in history["history"]] == [2.0, 4.0]


def test_list_transactions_names_the_item_and_the_batch(db_session):
    recipe = models.Recipes(name="Ledger Recipe", is_batch=True)
    db_session.add(recipe)
    db_session.commit()
    batch = models.Batches(
        recipe_id=recipe.id,
        batch_name="Ledger Batch",
        batch_number=1,
        batch_size=20.0,
        brewer="Tester",
        brew_date=datetime(2026, 10, 1, tzinfo=timezone.utc),
    )
    db_session.add(batch)
    db_session.commit()
    item = _item(db_session)
    _tx(db_session, item, -1, transaction_type="use", batch_id=batch.id)

    (row,) = stock_ledger_service.list_transactions(db_session, batch_id=batch.id)

    assert row["stock_item_name"] == "Pale Malt"
    assert row["batch_name"] == "Ledger Batch"


# --------------------------------------------------------------------------
# #561: receive once, order steps, rounding, weighted cost, zero cost, search
# --------------------------------------------------------------------------


def _receive(db, wanted_id, quantity=500, unit_cost=0.01):
    return stock_ledger_service.receive_order(
        db, wanted_id, ReceiveOrder(received_quantity=quantity, unit="g", unit_cost=unit_cost)
    )


def test_a_second_receive_is_refused_and_writes_nothing(db_session):
    """#561: receiving twice wrote a second purchase and doubled the stock."""
    wanted = WantedItem(custom_name="Gypsum", category="misc", quantity=1, status="shipped")
    db_session.add(wanted)
    db_session.commit()
    first = _receive(db_session, wanted.id)

    with pytest.raises(stock_ledger_service.WantedItemStateConflict) as caught:
        _receive(db_session, wanted.id, quantity=700)

    assert caught.value.detail.startswith("This item was already received on ")
    assert caught.value.detail.endswith(
        "and its purchase is on the stock ledger, so it cannot be received again."
    )
    (purchase,) = _transactions(db_session, first["stock_item_id"])
    assert purchase.quantity == 500
    db_session.refresh(wanted)
    assert wanted.received_quantity == 500


def test_a_cancelled_item_cannot_be_received(db_session):
    wanted = WantedItem(custom_name="Gypsum", category="misc", quantity=1, status="cancelled")
    db_session.add(wanted)
    db_session.commit()

    with pytest.raises(stock_ledger_service.WantedItemStateConflict) as caught:
        _receive(db_session, wanted.id)

    assert caught.value.detail == "This item is cancelled, so it cannot be received."
    assert db_session.query(StockTransaction).count() == 0


@pytest.mark.parametrize(
    "status, step, allowed",
    [
        ("wanted", "ordered", True),
        ("ordered", "ordered", True),
        ("shipped", "ordered", False),
        ("received", "ordered", False),
        ("cancelled", "ordered", False),
        ("wanted", "shipped", True),
        ("ordered", "shipped", True),
        ("shipped", "shipped", True),
        ("received", "shipped", False),
        ("cancelled", "shipped", False),
    ],
)
def test_order_steps_only_move_forward(db_session, status, step, allowed):
    """#561: mark ordered / shipped accepted any status, even a received one."""
    product = _product(db_session)
    wanted = WantedItem(custom_name="Gypsum", quantity=1, status=status)
    db_session.add(wanted)
    db_session.commit()

    def take_step():
        if step == "ordered":
            return stock_ledger_service.mark_as_ordered(
                db_session, wanted.id, MarkAsOrdered(supplier_id=product.supplier_id)
            )
        return stock_ledger_service.mark_as_shipped(
            db_session, wanted.id, MarkAsShipped(tracking_number="T1")
        )

    if allowed:
        assert take_step().status == step
    else:
        with pytest.raises(stock_ledger_service.WantedItemStateConflict):
            take_step()
        db_session.refresh(wanted)
        assert wanted.status == status


def test_a_received_item_cannot_be_marked_shipped_again(db_session):
    wanted = WantedItem(custom_name="Gypsum", category="misc", quantity=1, status="shipped")
    db_session.add(wanted)
    db_session.commit()
    _receive(db_session, wanted.id)

    with pytest.raises(stock_ledger_service.WantedItemStateConflict) as caught:
        stock_ledger_service.mark_as_shipped(
            db_session, wanted.id, MarkAsShipped(tracking_number="again")
        )

    assert "cannot be marked as shipped again" in caught.value.detail
    db_session.refresh(wanted)
    assert (wanted.status, wanted.tracking_number) == ("received", None)


def test_adjustment_to_the_float_sum_is_no_change(db_session):
    """#561: 0.1 + 0.2 in the database is 0.30000000000000004, and adjusting
    to 0.3 wrote a ~5e-17 transaction instead of refusing a no-op."""
    item = _item(db_session)
    _tx(db_session, item, 0.1)
    _tx(db_session, item, 0.2)

    with pytest.raises(NoAdjustmentNeeded):
        stock_ledger_service.record_adjustment(
            db_session,
            AdjustmentTransaction(
                stock_item_id=item.id, new_quantity=0.3, unit="kg", reason="count"
            ),
        )
    assert len(_transactions(db_session, item.id)) == 2

    tx = stock_ledger_service.record_adjustment(
        db_session,
        AdjustmentTransaction(
            stock_item_id=item.id, new_quantity=0.4, unit="kg", reason="count"
        ),
    )
    assert tx.quantity == 0.1


def test_average_cost_is_weighted_by_quantity(db_session):
    """#561: 25 kg at 1.00 and a 1 kg top-up at 5.00 is 30.00 of stock, not
    the 78.00 a plain AVG(unit_cost) of 3.00 made of it."""
    item = _item(db_session)
    _tx(db_session, item, 25.0, unit_cost=1.0)
    _tx(db_session, item, 1.0, unit_cost=5.0)
    _tx(db_session, item, 4.0)  # unpriced: says nothing about price
    _tx(db_session, item, -4.0, transaction_type="use")

    single = stock_ledger_service.get_stock_balance(db_session, item.id)
    many = stock_ledger_service.get_stock_balances(db_session, [item.id])

    # To the eight places ``unit_cost`` keeps since 0089_column_types (#607).
    expected = (Decimal("30") / Decimal("26")).quantize(Decimal("0.00000001"))
    assert single["average_cost"] == expected
    assert many[item.id]["average_cost"] == expected
    dashboard = stock_ledger_service.inventory_dashboard(db_session)
    assert dashboard["total_value"] == pytest.approx(30.0, abs=0.01)


def test_a_free_purchase_counts_in_the_average_cost(db_session):
    """1 kg at 4.00 and 3 kg given away free is 4.00 over 4 kg: 1.00."""
    item = _item(db_session)
    _tx(db_session, item, 1.0, unit_cost=4.0)
    _tx(db_session, item, 3.0, unit_cost=0.0)

    balance = stock_ledger_service.get_stock_balance(db_session, item.id)

    assert balance["average_cost"] == Decimal("1.0000")


def test_cost_history_keeps_a_zero_cost_purchase(db_session):
    """#561: a purchase at 0 was left out of min/avg/max and shown as null."""
    item = _item(db_session)
    _tx(db_session, item, 1, unit_cost=0.0, when=datetime(2026, 1, 1, tzinfo=timezone.utc))
    _tx(db_session, item, 3, unit_cost=4.0, when=datetime(2026, 2, 1, tzinfo=timezone.utc))

    history = stock_ledger_service.item_cost_history(db_session, item.id)

    assert (history["min_cost"], history["max_cost"], history["average_cost"]) == (
        0.0,
        4.0,
        3.0,
    )
    assert [row["unit_cost"] for row in history["history"]] == [0.0, 4.0]


def test_a_zero_priced_product_is_estimated_at_zero(db_session):
    """#561: a 0-priced product got no estimate at all."""
    product = _product(db_session, price=Decimal("0"))

    wanted = stock_ledger_service.add_product_to_shopping_list(
        db_session, product.id, quantity=2
    )

    assert wanted.estimated_cost is not None
    assert float(wanted.estimated_cost) == 0.0


def test_an_explicit_zero_total_cost_is_kept(db_session):
    """#561: ``total_cost=0`` was overwritten with quantity x unit cost."""
    item = _item(db_session)

    tx = stock_ledger_service.create_transaction(
        db_session,
        StockTransactionCreate(
            stock_item_id=item.id,
            transaction_type="gift_in",
            quantity=2.0,
            unit="kg",
            unit_cost=3.0,
            total_cost=0,
        ),
    )
    assert float(tx.total_cost) == 0.0

    free = stock_ledger_service.create_transaction(
        db_session,
        StockTransactionCreate(
            stock_item_id=item.id,
            transaction_type="purchase",
            quantity=2.0,
            unit="kg",
            unit_cost=0,
        ),
    )
    assert free.total_cost is not None and float(free.total_cost) == 0.0


@pytest.mark.parametrize(
    "search, expected", [("100%", ["100% Oats"]), ("_", ["Low_Alpha"])]
)
def test_search_takes_percent_and_underscore_literally(db_session, search, expected):
    """#561: ``%`` and ``_`` went into ILIKE as wildcards."""
    for name in ("100% Oats", "1000 Pils", "Low_Alpha", "Pale"):
        _item(db_session, name=name)

    rows = stock_ledger_service.list_stock_items(db_session, search=search)

    assert [row["name"] for row in rows] == expected


def test_wanted_from_malt_product_is_a_fermentable_counted_in_packs(db_session):
    """#591.1 and #589.3: "malt" is not an item category; the unit is packs."""
    product = _product(db_session, category="malt", price=Decimal("2.00"))
    product.package_unit = "kg"
    db_session.commit()

    wanted = stock_ledger_service.add_product_to_shopping_list(
        db_session, product.id, quantity=3
    )

    assert wanted.category == "fermentable"
    assert (wanted.quantity, wanted.unit) == (3, "pkg")
    assert float(wanted.estimated_cost) == 6.0


def test_wanted_from_product_writes_nothing_the_response_would_refuse(db_session):
    """#591.1: the row was committed before the response failed, so a retry doubled it."""
    product = _product(db_session)

    with pytest.raises(stock_ledger_service.WantedItemNotStorable) as caught:
        stock_ledger_service.add_product_to_shopping_list(
            db_session, product.id, priority="someday"
        )

    assert "priority" in caught.value.detail
    db_session.expire_all()
    assert db_session.query(WantedItem).count() == 0


@pytest.mark.parametrize(
    "category, expected",
    [
        ("malt", "fermentable"), (" Grains ", "fermentable"), ("sugar", "fermentable"),
        ("hop", "hop"), ("HOPS", "hop"), ("yeasts", "yeast"), ("miscs", "misc"),
        ("consumables", "consumable"), ("equipment", "equipment"),
        ("other", "other"), ("apparel", "other"), ("", "other"), (None, "other"),
    ],
)
def test_item_category_for_product(category, expected):
    assert stock_ledger_service.item_category_for_product(category) == expected


def test_item_from_hops_product_is_a_hop(db_session):
    """The stock item from a "hops" product had the same response-model 500."""
    product = _product(db_session, category="hops")

    item = stock_ledger_service.create_stock_item_from_product(db_session, product.id)

    assert (item.category, item.default_unit) == ("hop", "g")
