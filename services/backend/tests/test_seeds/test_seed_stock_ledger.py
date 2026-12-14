"""The ledger seed that replaced the startup bootstrap (#219 T3, item 2).

Startup used to fill ``stock_items``/``stock_transactions`` from the legacy
``inventory_*`` tables whenever the ledger was empty. That only ever served a
database seeded by ``seed_data.py``, so the seed writes them now and the boot
path writes nothing.
"""

from sqlalchemy import func

import Database.Models as models
from seed_data import seed_stock_ledger


def test_seeding_writes_items_and_their_transactions(db_session):
    seed_stock_ledger(db_session)

    items = db_session.query(models.StockItem).all()
    assert len(items) == 8
    # Every item has at least its purchase, or the Inventory section shows an
    # item with no stock and no history.
    for item in items:
        transactions = (
            db_session.query(models.StockTransaction)
            .filter(models.StockTransaction.stock_item_id == item.id)
            .all()
        )
        assert transactions, f"{item.name} has no ledger entry"
        assert any(t.transaction_type == "purchase" for t in transactions)


def test_stock_on_hand_is_positive_and_less_than_what_was_bought(db_session):
    """Stock on hand is ``SUM(quantity)``, so a 'use' has to be negative.

    A seed that wrote usage as a positive quantity would read as more stock
    than was ever bought, which is the kind of wrong number that makes the
    Inventory section untrustworthy rather than merely empty.
    """
    seed_stock_ledger(db_session)

    for item in db_session.query(models.StockItem).all():
        on_hand = (
            db_session.query(func.sum(models.StockTransaction.quantity))
            .filter(models.StockTransaction.stock_item_id == item.id)
            .scalar()
        )
        purchased = (
            db_session.query(func.sum(models.StockTransaction.quantity))
            .filter(
                models.StockTransaction.stock_item_id == item.id,
                models.StockTransaction.transaction_type == "purchase",
            )
            .scalar()
        )
        assert 0 < on_hand <= purchased, f"{item.name}: {on_hand} of {purchased}"


def test_seeding_twice_does_not_duplicate_the_ledger(db_session):
    """``clear_database`` does not clear the ledger, so the seed guards itself."""
    seed_stock_ledger(db_session)
    before = db_session.query(models.StockItem).count()

    seed_stock_ledger(db_session)

    assert db_session.query(models.StockItem).count() == before
