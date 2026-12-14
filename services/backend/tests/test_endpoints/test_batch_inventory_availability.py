"""
Tests for batch ingredient on-hand lookup (issue #111).

_get_total_inventory_for_item used to be a stub returning 0.0; it now sums the
stock ledger. These cover the real-balance behaviour.
"""


from api.endpoints.batches import _get_total_inventory_for_item
from Database.Models.stock_ledger import StockItem, StockTransaction
from Database.timestamps import utc_now


def _item(db, name, category, unit="kg"):
    item = StockItem(name=name, category=category, default_unit=unit, is_active=True)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def _txn(db, item_id, qty, txn_type="purchase", unit="kg"):
    db.add(
        StockTransaction(
            stock_item_id=item_id,
            transaction_type=txn_type,
            quantity=qty,
            unit=unit,
            transaction_date=utc_now(),
        )
    )
    db.commit()


def test_no_stock_returns_zero(db_session):
    assert _get_total_inventory_for_item(db_session, "fermentable", "Pilsner") == 0.0


def test_empty_name_returns_zero(db_session):
    assert _get_total_inventory_for_item(db_session, "fermentable", "") == 0.0


def test_sums_purchases(db_session):
    item = _item(db_session, "Pilsner Malt", "fermentable")
    _txn(db_session, item.id, 25)
    _txn(db_session, item.id, 5)
    assert _get_total_inventory_for_item(
        db_session, "fermentable", "Pilsner Malt"
    ) == 30.0


def test_net_of_use(db_session):
    item = _item(db_session, "Cascade", "hop", unit="g")
    _txn(db_session, item.id, 100, unit="g")
    _txn(db_session, item.id, -30, txn_type="use", unit="g")
    assert _get_total_inventory_for_item(db_session, "hop", "Cascade") == 70.0


def test_name_match_is_case_insensitive(db_session):
    item = _item(db_session, "Maris Otter", "fermentable")
    _txn(db_session, item.id, 10)
    assert _get_total_inventory_for_item(
        db_session, "fermentable", "  maris otter  "
    ) == 10.0


def test_category_must_match(db_session):
    item = _item(db_session, "Sharedname", "fermentable")
    _txn(db_session, item.id, 10)
    # Same name, different category requested -> not counted.
    assert _get_total_inventory_for_item(db_session, "hop", "Sharedname") == 0.0
